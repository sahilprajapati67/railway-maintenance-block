"""
Seed demo dataset for RailSync Decision Support Platform:
- Departments: ENG, TRD, SNT
- 4 Users with hashed passwords (one per role)
- Corridor, Stations, Sections, Routes, RouteEdges from synthetic corridor
- 10 Trains & TrainRuns
- Assets (Track, Bridge, OHE, Signal, Track Circuit)
- 4 Resources (Crew & Equipment) with availability calendars
- 25 Maintenance Tasks across all departments with varied severity/urgency/overdue
- 3 Deliberate conflict cases (train overlap, resource contention, task duration mismatch)
- 2 Compatible cross-department pairs
- 5 Simulation Scenario packs
All data tagged with data_source_type='SIMULATED' and appropriate provenance.
Idempotent: skips already inserted records or updates them.
Use --planner-only to seed simulated data without an active shared-password admin.
"""

import argparse
import json
import os
from datetime import datetime, timedelta, timezone

from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.entities import (
    Asset,
    Corridor,
    Department,
    MaintenanceBlock,
    MaintenanceTask,
    RailwaySection,
    Resource,
    ResourceAvailability,
    Route,
    RouteEdge,
    RouteStop,
    SimulationScenario,
    Station,
    Train,
    TrainRun,
    User,
)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
DEMO_PASSWORD = "railsync_demo_2026"  # Public password; production seed mode must exclude privileged roles.


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def seed_database(db: Session, *, demo_user_emails: set[str] | None = None) -> dict:
    # 1. Departments
    dept_map = {}
    dept_specs = [
        (
            "ENG",
            "Civil & Permanent Way Engineering",
            "Maintains track bed, rails, bridges, and right-of-way",
        ),
        (
            "TRD",
            "Traction Distribution",
            "Maintains overhead 25kV electric equipment, masts, and substations",
        ),
        (
            "SNT",
            "Signalling & Telecommunications",
            "Maintains interlocking, point machines, track circuits, and signals",
        ),
    ]
    for code, name, desc in dept_specs:
        dept = db.execute(
            select(Department).where(Department.code == code)
        ).scalar_one_or_none()
        if not dept:
            dept = Department(code=code, name=name, description=desc)
            db.add(dept)
            db.flush()
        dept_map[code] = dept

    # 2. Demo Users (one per role)
    # The published shared password is only safe for the planner-only seed profile.
    demo_pw = get_password_hash(DEMO_PASSWORD)
    user_specs = [
        ("admin@railsync.demo", "System Administrator", "ADMIN", dept_map["ENG"].id),
        (
            "planner@railsync.demo",
            "Chief Section Planner",
            "PLANNER",
            dept_map["ENG"].id,
        ),
        (
            "coordinator@railsync.demo",
            "TRD Area Coordinator",
            "DEPARTMENT_COORDINATOR",
            dept_map["TRD"].id,
        ),
        ("reviewer@railsync.demo", "Operating Review Officer", "REVIEWER", None),
    ]
    unknown_emails = (
        demo_user_emails - {email for email, *_ in user_specs}
        if demo_user_emails is not None
        else set()
    )
    if unknown_emails:
        raise ValueError(
            f"Unknown demo user email(s): {', '.join(sorted(unknown_emails))}"
        )

    users = []
    for email, full_name, role, d_id in user_specs:
        user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if demo_user_emails is not None and email not in demo_user_emails:
            if user is not None:
                user.is_active = False
            continue
        if not user:
            user = User(
                email=email,
                password_hash=demo_pw,
                full_name=full_name,
                role=role,
                department_id=d_id,
            )
            db.add(user)
            db.flush()
        users.append(user)

    # 3. Corridor & Stations from synthetic GeoJSON
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    geojson_path = os.path.join(repo_root, "data", "seed", "corridor.geojson")
    with open(geojson_path, "r", encoding="utf-8") as f:
        corridor_data = json.load(f)

    corridor = db.execute(
        select(Corridor).where(Corridor.code == corridor_data["corridor_code"])
    ).scalar_one_or_none()
    if not corridor:
        corridor = Corridor(
            code=corridor_data["corridor_code"],
            name=corridor_data["name"],
            region_label="Central Region - Demo Division",
            description="Synthetic academic test corridor for maintenance block optimization",
            is_demo=True,
            data_source_type="SIMULATED",
            source_name="generate_corridor.py",
            dataset_version="1.0.0",
        )
        db.add(corridor)
        db.flush()

    # Load Stations
    station_map = {}
    for feat in corridor_data["features"]:
        if feat["properties"].get("feature_type") == "station":
            p = feat["properties"]
            coords = feat["geometry"]["coordinates"]
            sta = db.execute(
                select(Station).where(Station.code == p["station_code"])
            ).scalar_one_or_none()
            if not sta:
                sta = Station(
                    code=p["station_code"],
                    name=p["station_name"],
                    longitude=coords[0],
                    latitude=coords[1],
                    zone_name="Central Railway (Demo)",
                    division_name="Bhopal Demo Division",
                    data_source_type="SIMULATED",
                    source_name="generate_corridor.py",
                )
                db.add(sta)
                db.flush()
            station_map[p["station_code"]] = sta
            station_map[p["station_code"]] = sta

    # Load Sections
    section_map = {}
    for feat in corridor_data["features"]:
        if feat["properties"].get("feature_type") == "track_section":
            p = feat["properties"]
            sec = db.execute(
                select(RailwaySection).where(
                    RailwaySection.section_code == p["section_code"]
                )
            ).scalar_one_or_none()
            if not sec:
                sec = RailwaySection(
                    corridor_id=corridor.id,
                    from_station_id=station_map[p["from_station_code"]].id,
                    to_station_id=station_map[p["to_station_code"]].id,
                    section_code=p["section_code"],
                    distance_km=p["distance_km"],
                    track_count=p["track_count"],
                    geometry=feat["geometry"],
                    geometry_source="generate_corridor.py",
                    status="NORMAL",
                    data_source_type="SIMULATED",
                    source_name="generate_corridor.py",
                )
                db.add(sec)
                db.flush()
            section_map[p["section_code"]] = sec

    # 4. Routes (Main Trunk Route + Loop Route)
    route_main = db.execute(
        select(Route).where(Route.code == "ROUTE-MAIN")
    ).scalar_one_or_none()
    if not route_main:
        route_main = Route(
            code="ROUTE-MAIN",
            name="Main Trunk Express Line",
            corridor_id=corridor.id,
            total_distance_km=sum(
                section_map[s].distance_km
                for s in ["SEC-01", "SEC-02", "SEC-03", "SEC-04", "SEC-05"]
            ),
            data_source_type="SIMULATED",
        )
        db.add(route_main)
        db.flush()

        main_sections = ["SEC-01", "SEC-02", "SEC-03", "SEC-04", "SEC-05"]
        main_stations = ["STA-01", "STA-02", "STA-03", "STA-04", "STA-05", "STA-06"]
        for i, s_code in enumerate(main_sections):
            sec = section_map[s_code]
            db.add(
                RouteEdge(
                    route_id=route_main.id,
                    sequence_no=i + 1,
                    section_id=sec.id,
                    from_station_id=sec.from_station_id,
                    to_station_id=sec.to_station_id,
                    geometry=sec.geometry,
                    length_m=float(sec.distance_km * 1000),
                    direction="UP",
                )
            )
        for i, st_code in enumerate(main_stations):
            db.add(
                RouteStop(
                    route_id=route_main.id,
                    station_id=station_map[st_code].id,
                    sequence_no=i + 1,
                    arrival_offset_minutes=i * 20 if i > 0 else 0,
                    departure_offset_minutes=i * 20 + 2
                    if i < len(main_stations) - 1
                    else None,
                )
            )
        db.flush()

    route_loop = db.execute(
        select(Route).where(Route.code == "ROUTE-LOOP")
    ).scalar_one_or_none()
    if not route_loop:
        route_loop = Route(
            code="ROUTE-LOOP",
            name="Vindhya Loop Route",
            corridor_id=corridor.id,
            total_distance_km=sum(
                section_map[s].distance_km
                for s in ["SEC-01", "SEC-02", "SEC-06", "SEC-07", "SEC-08", "SEC-05"]
            ),
            data_source_type="SIMULATED",
        )
        db.add(route_loop)
        db.flush()

        loop_sections = ["SEC-01", "SEC-02", "SEC-06", "SEC-07", "SEC-08", "SEC-05"]
        loop_stations = [
            "STA-01",
            "STA-02",
            "STA-03",
            "STA-07",
            "STA-08",
            "STA-05",
            "STA-06",
        ]
        for i, s_code in enumerate(loop_sections):
            sec = section_map[s_code]
            db.add(
                RouteEdge(
                    route_id=route_loop.id,
                    sequence_no=i + 1,
                    section_id=sec.id,
                    from_station_id=sec.from_station_id,
                    to_station_id=sec.to_station_id,
                    geometry=sec.geometry,
                    length_m=float(sec.distance_km * 1000),
                    direction="UP",
                )
            )
        for i, st_code in enumerate(loop_stations):
            db.add(
                RouteStop(
                    route_id=route_loop.id,
                    station_id=station_map[st_code].id,
                    sequence_no=i + 1,
                    arrival_offset_minutes=i * 25 if i > 0 else 0,
                    departure_offset_minutes=i * 25 + 3
                    if i < len(loop_stations) - 1
                    else None,
                )
            )
        db.flush()

    def route_geometry(section_codes: list[str]) -> dict:
        coordinates: list[list[float]] = []
        for section_code in section_codes:
            section_geometry = section_map[section_code].geometry
            if not section_geometry:
                continue
            section_coordinates = section_geometry.get("coordinates", [])
            if not coordinates:
                coordinates.extend(section_coordinates)
            else:
                coordinates.extend(
                    section_coordinates[1:] if section_coordinates else []
                )
        return {"type": "LineString", "coordinates": coordinates}

    route_main.geometry = route_geometry(
        ["SEC-01", "SEC-02", "SEC-03", "SEC-04", "SEC-05"]
    )
    route_loop.geometry = route_geometry(
        ["SEC-01", "SEC-02", "SEC-06", "SEC-07", "SEC-08", "SEC-05"]
    )
    db.flush()

    # 5. Trains & TrainRuns (10 trains)
    train_types = ["EXPRESS", "PASSENGER", "GOODS", "SUBURBAN"]
    trains = []
    now = datetime.now(timezone.utc).replace(hour=8, minute=0, second=0, microsecond=0)
    today = now.date()
    for i in range(1, 11):
        num = f"DEMO-{12000 + i}"
        t = db.execute(
            select(Train).where(Train.train_number == num)
        ).scalar_one_or_none()
        if not t:
            t_type = train_types[i % len(train_types)]
            t = Train(
                train_number=num,
                train_name=f"Demo {t_type.capitalize()} #{i}",
                train_type=t_type,
                is_simulated=True,
                data_source_type="SIMULATED",
            )
            db.add(t)
            db.flush()

            r = route_main if i % 2 == 0 else route_loop
            start_time = now + timedelta(minutes=i * 5)
            end_time = start_time + timedelta(hours=2, minutes=15)
            tr = TrainRun(
                train_id=t.id,
                route_id=r.id,
                service_date=today,
                scheduled_start_at=start_time,
                scheduled_end_at=end_time,
                simulated_delay_minutes=15 if i == 3 else 0,
                status="SCHEDULED",
                data_source_type="SIMULATED",
            )
            db.add(tr)
        else:
            r = route_main if i % 2 == 0 else route_loop
            start_time = now + timedelta(minutes=i * 5)
            tr = db.execute(
                select(TrainRun).where(TrainRun.train_id == t.id)
            ).scalar_one_or_none()
            if tr:
                tr.route_id = r.id
                tr.service_date = today
                tr.scheduled_start_at = start_time
                tr.scheduled_end_at = start_time + timedelta(hours=2, minutes=15)
                tr.simulated_delay_minutes = 15 if i == 3 else 0
                tr.status = "SCHEDULED"
                tr.data_source_type = "SIMULATED"
        trains.append(t)
    db.flush()

    # 6. Assets across sections
    assets = []
    asset_types = ["TRACK", "OHE", "SIGNAL", "TRACK_CIRCUIT", "BRIDGE"]
    asset_counter = 1
    for s_code, sec in section_map.items():
        for at in asset_types:
            a_code = f"AST-{sec.section_code}-{at}"
            ast = db.execute(
                select(Asset).where(Asset.asset_code == a_code)
            ).scalar_one_or_none()
            if not ast:
                ast = Asset(
                    asset_code=a_code,
                    asset_type=at,
                    name=f"{at} Unit {sec.section_code}",
                    section_id=sec.id,
                    criticality="CRITICAL" if at in ["TRACK", "BRIDGE"] else "HIGH",
                    condition_score=85.0 - (asset_counter % 35),
                    data_source_type="SIMULATED",
                )
                db.add(ast)
                db.flush()
            assets.append(ast)
            asset_counter += 1

    # 7. Resources (4 resources: CREW & EQUIPMENT)
    res_specs = [
        (
            "CREW-ENG-01",
            "Civil Gang North (12 Trackmen)",
            "CREW",
            dept_map["ENG"].id,
            ["TRACK_TAMPING", "RAIL_WELDING", "BRIDGE_MAINTENANCE"],
        ),
        (
            "MACH-ENG-01",
            "Ballast Regulator Machine",
            "EQUIPMENT",
            dept_map["ENG"].id,
            ["BALLAST_TAMPING_MACHINE"],
        ),
        (
            "CREW-TRD-01",
            "OHE Tower Wagon & Linemen",
            "CREW",
            dept_map["TRD"].id,
            ["OHE_ISOLATION", "CANTILEVER_ADJUST"],
        ),
        (
            "CREW-SNT-01",
            "Signalling Inspection Squad",
            "CREW",
            dept_map["SNT"].id,
            ["POINT_MACHINE_OVERHAUL", "AXLE_COUNTER_TEST"],
        ),
    ]
    for r_code, r_name, r_type, d_id, skills in res_specs:
        res = db.execute(
            select(Resource).where(Resource.resource_code == r_code)
        ).scalar_one_or_none()
        if not res:
            res = Resource(
                resource_code=r_code,
                name=r_name,
                resource_type=r_type,
                department_id=d_id,
                capacity=1,
                skills=skills,
                data_source_type="SIMULATED",
            )
            db.add(res)
            db.flush()
        else:
            res.skills = skills
        availability = db.execute(
            select(ResourceAvailability).where(
                ResourceAvailability.resource_id == res.id,
                ResourceAvailability.availability_status == "AVAILABLE",
            )
        ).scalar_one_or_none()
        if availability is None:
            availability = ResourceAvailability(resource_id=res.id)
            db.add(availability)
        availability.available_from = now - timedelta(
            hours=4 if r_code in {"CREW-ENG-01", "CREW-TRD-01"} else 2
        )
        availability.available_to = now + timedelta(hours=24)
        availability.availability_status = "AVAILABLE"
    db.flush()

    # 8. Maintenance Tasks (25 tasks across ENG, TRD, SNT)
    task_specs = [
        (
            "Routine Track Tamping",
            dept_map["ENG"],
            "SEC-01",
            "TRACK",
            "MEDIUM",
            "ROUTINE",
            120,
            48,
            "COMPAT-SEC01-PAIR",
        ),
        (
            "OHE Tension Wire Adjustment",
            dept_map["TRD"],
            "SEC-01",
            "OHE",
            "HIGH",
            "SOON",
            90,
            36,
            "COMPAT-SEC01-PAIR",
        ),
        (
            "Point Machine Lubrication",
            dept_map["SNT"],
            "SEC-02",
            "SIGNAL",
            "LOW",
            "ROUTINE",
            60,
            72,
            "COMPAT-SEC02-PAIR",
        ),
        (
            "Insulated Rail Joint Replacement",
            dept_map["ENG"],
            "SEC-02",
            "TRACK",
            "HIGH",
            "SOON",
            60,
            40,
            "COMPAT-SEC02-PAIR",
        ),
        (
            "Critical Rail Fracture Ultrasonic Check",
            dept_map["ENG"],
            "SEC-03",
            "TRACK",
            "CRITICAL",
            "IMMEDIATE",
            150,
            -12,
            None,
        ),
        (
            "Bridge Bearing Greasing",
            dept_map["ENG"],
            "SEC-04",
            "BRIDGE",
            "HIGH",
            "SOON",
            180,
            24,
            None,
        ),
        (
            "Substation Transformer Testing",
            dept_map["TRD"],
            "SEC-05",
            "OHE",
            "MEDIUM",
            "ROUTINE",
            120,
            60,
            None,
        ),
        (
            "Track Circuit Relay Recalibration",
            dept_map["SNT"],
            "SEC-03",
            "TRACK_CIRCUIT",
            "CRITICAL",
            "URGENT",
            90,
            8,
            None,
        ),
        (
            "Turnout Diamond Crossing Renewal",
            dept_map["ENG"],
            "SEC-06",
            "TRACK",
            "HIGH",
            "URGENT",
            240,
            16,
            None,
        ),
        (
            "Cantilever Mast Corrosion Treatment",
            dept_map["TRD"],
            "SEC-07",
            "OHE",
            "LOW",
            "ROUTINE",
            120,
            120,
            None,
        ),
        (
            "Axle Counter Sensor Replacement",
            dept_map["SNT"],
            "SEC-08",
            "SIGNAL",
            "HIGH",
            "SOON",
            75,
            30,
            None,
        ),
        (
            "Ballast Cleaning Machine Run",
            dept_map["ENG"],
            "SEC-05",
            "TRACK",
            "MEDIUM",
            "SOON",
            300,
            48,
            None,
        ),
        (
            "Dropper Wire Replacement",
            dept_map["TRD"],
            "SEC-02",
            "OHE",
            "LOW",
            "ROUTINE",
            60,
            96,
            None,
        ),
        (
            "Signal Lens & LED Matrix Check",
            dept_map["SNT"],
            "SEC-01",
            "SIGNAL",
            "LOW",
            "ROUTINE",
            45,
            100,
            None,
        ),
        (
            "Flash Butt Weld Repair",
            dept_map["ENG"],
            "SEC-07",
            "TRACK",
            "CRITICAL",
            "IMMEDIATE",
            120,
            -4,
            None,
        ),
        (
            "Emergency S&T Cable Fault Rectification",
            dept_map["SNT"],
            "SEC-04",
            "SIGNAL",
            "CRITICAL",
            "IMMEDIATE",
            180,
            -2,
            None,
        ),
        (
            "OHE Insulator Power Wash",
            dept_map["TRD"],
            "SEC-06",
            "OHE",
            "MEDIUM",
            "ROUTINE",
            90,
            50,
            None,
        ),
        (
            "Track Alignment Sleeper Packing",
            dept_map["ENG"],
            "SEC-08",
            "TRACK",
            "HIGH",
            "SOON",
            120,
            36,
            None,
        ),
        (
            "Signal Interlocking Logic Sanity Run",
            dept_map["SNT"],
            "SEC-05",
            "SIGNAL",
            "MEDIUM",
            "ROUTINE",
            60,
            80,
            None,
        ),
        (
            "Neutral Section Assembly Overhaul",
            dept_map["TRD"],
            "SEC-03",
            "OHE",
            "HIGH",
            "URGENT",
            150,
            14,
            None,
        ),
        (
            "Track Scour Mitigation near Bridge",
            dept_map["ENG"],
            "SEC-04",
            "BRIDGE",
            "CRITICAL",
            "URGENT",
            180,
            10,
            None,
        ),
        (
            "Audio Frequency Track Circuit Audit",
            dept_map["SNT"],
            "SEC-06",
            "TRACK_CIRCUIT",
            "LOW",
            "ROUTINE",
            90,
            120,
            None,
        ),
        (
            "Section Insulator Contact Strip Check",
            dept_map["TRD"],
            "SEC-08",
            "OHE",
            "MEDIUM",
            "ROUTINE",
            60,
            70,
            None,
        ),
        (
            "High-Speed Curve Realignment",
            dept_map["ENG"],
            "SEC-02",
            "TRACK",
            "HIGH",
            "SOON",
            180,
            32,
            None,
        ),
        (
            "Level Crossing Gate Lock Replacement",
            dept_map["SNT"],
            "SEC-07",
            "SIGNAL",
            "HIGH",
            "URGENT",
            100,
            18,
            None,
        ),
    ]

    for idx, (
        title,
        dept,
        sec_code,
        a_type,
        sev,
        urg,
        dur,
        due_off,
        compat,
    ) in enumerate(task_specs):
        t_code = f"TSK-2026-{100 + idx}"
        tsk = db.execute(
            select(MaintenanceTask).where(MaintenanceTask.task_code == t_code)
        ).scalar_one_or_none()
        sec = section_map[sec_code]
        ast = next(
            (a for a in assets if a.section_id == sec.id and a.asset_type == a_type),
            assets[0],
        )
        due_dt = now + timedelta(hours=due_off)
        required_skill = {
            ("ENG", "TRACK"): (
                "RAIL_WELDING"
                if any(word in title.lower() for word in ("weld", "fracture", "joint"))
                else "TRACK_TAMPING"
            ),
            ("ENG", "BRIDGE"): "BRIDGE_MAINTENANCE",
            ("TRD", "OHE"): (
                "CANTILEVER_ADJUST"
                if any(word in title.lower() for word in ("mast", "cantilever"))
                else "OHE_ISOLATION"
            ),
            ("SNT", "SIGNAL"): (
                "AXLE_COUNTER_TEST"
                if "counter" in title.lower()
                else "POINT_MACHINE_OVERHAUL"
            ),
            ("SNT", "TRACK_CIRCUIT"): "AXLE_COUNTER_TEST",
        }[(dept.code, a_type)]
        required_equipment = (
            ["BALLAST_TAMPING_MACHINE"]
            if title == "Ballast Cleaning Machine Run"
            else []
        )
        if title == "Ballast Cleaning Machine Run":
            window_start = now + timedelta(hours=1)
            window_end = now + timedelta(hours=5)
        elif title in {"Routine Track Tamping", "OHE Tension Wire Adjustment"}:
            window_start = now - timedelta(hours=4)
            window_end = now - timedelta(hours=2)
        else:
            window_start = None
            window_end = None
        if not tsk:
            tsk = MaintenanceTask(
                task_code=t_code,
                title=title,
                department_id=dept.id,
                asset_id=ast.id,
                section_id=sec.id,
                defect_category=a_type,
                severity=sev,
                urgency=urg,
                status="OPEN",
                estimated_duration_minutes=dur,
                due_at=due_dt,
                reported_at=now - timedelta(days=2),
                compatible_group_key=compat,
                required_skills=[required_skill],
                required_equipment=required_equipment,
                earliest_start_at=window_start,
                latest_finish_at=window_end,
                data_source_type="SIMULATED",
            )
            db.add(tsk)
        else:
            tsk.required_skills = [required_skill]
            tsk.required_equipment = required_equipment
            tsk.earliest_start_at = window_start
            tsk.latest_finish_at = window_end
    db.flush()

    # 9. Maintenance Blocks
    block_specs = [
        ("BLK-SEC01-MORNING", "SEC-01", 3, 6, "CANDIDATE", "AVAILABLE"),
        ("BLK-SEC02-AFTERNOON", "SEC-02", 7, 9, "CANDIDATE", "AVAILABLE"),
        ("BLK-SEC03-NIGHT", "SEC-03", 14, 18, "PROPOSED", "PROPOSED"),
    ]
    for b_code, sec_code, s_off, e_off, b_type, b_status in block_specs:
        blk = db.execute(
            select(MaintenanceBlock).where(MaintenanceBlock.block_code == b_code)
        ).scalar_one_or_none()
        if not blk:
            db.add(
                MaintenanceBlock(
                    block_code=b_code,
                    section_id=section_map[sec_code].id,
                    starts_at=now + timedelta(hours=s_off),
                    ends_at=now + timedelta(hours=e_off),
                    block_type=b_type,
                    status=b_status,
                    data_source_type="SIMULATED",
                )
            )
    db.flush()

    # 10. The 5 Simulation Scenarios
    shared_department_pairs = [["ENG", "SNT"], ["ENG", "TRD"]]
    cross_department_pairs = [["ENG", "TRD"]]
    scen_specs = [
        (
            "normal_operations",
            "SIMULATED normal traffic with schedulable maintenance resources.",
            42,
            1.0,
            True,
            {
                "seed_pack_version": 1,
                "traffic_density": "NORMAL",
                "travel_time_multiplier": 1.0,
                "train_delay_overrides": {},
                "unavailable_resource_codes": [],
                "compatible_department_pairs": shared_department_pairs,
            },
        ),
        (
            "peak_traffic",
            "SIMULATED high traffic with longer section occupancy intervals.",
            101,
            2.0,
            False,
            {
                "seed_pack_version": 1,
                "traffic_density": "HIGH",
                "travel_time_multiplier": 1.5,
                "train_delay_overrides": {},
                "unavailable_resource_codes": [],
                "compatible_department_pairs": shared_department_pairs,
            },
        ),
        (
            "train_delay_disruption",
            "A SIMULATED 45-minute delay on DEMO-12004 changes section windows.",
            202,
            1.0,
            False,
            {
                "seed_pack_version": 1,
                "traffic_density": "NORMAL",
                "travel_time_multiplier": 1.0,
                "train_delay_overrides": {"DEMO-12004": 45},
                "unavailable_resource_codes": [],
                "compatible_department_pairs": shared_department_pairs,
            },
        ),
        (
            "resource_shortage",
            "SIMULATED emergency relocation makes the TRD crew unavailable.",
            303,
            1.0,
            False,
            {
                "seed_pack_version": 1,
                "traffic_density": "NORMAL",
                "travel_time_multiplier": 1.0,
                "train_delay_overrides": {},
                "unavailable_resource_codes": ["CREW-TRD-01"],
                "compatible_department_pairs": shared_department_pairs,
            },
        ),
        (
            "cross_department_shared_block",
            "SIMULATED coordinated ENG and TRD maintenance on a shared section.",
            404,
            1.0,
            False,
            {
                "seed_pack_version": 1,
                "traffic_density": "NORMAL",
                "travel_time_multiplier": 1.0,
                "train_delay_overrides": {},
                "unavailable_resource_codes": [],
                "compatible_department_pairs": cross_department_pairs,
            },
        ),
    ]
    for name, desc, seed, mult, active, cfg in scen_specs:
        scen = db.execute(
            select(SimulationScenario).where(SimulationScenario.name == name)
        ).scalar_one_or_none()
        if not scen:
            db.add(
                SimulationScenario(
                    name=name,
                    description=desc,
                    seed=seed,
                    speed_multiplier=mult,
                    is_active=active,
                    scenario_config=cfg,
                    simulation_start_at=now,
                )
            )
        else:
            scen.seed = seed
            scen.speed_multiplier = mult
            scen.is_active = active
            scen.scenario_config = cfg
            scen.simulation_start_at = now
    db.commit()

    return {
        "departments": len(dept_map),
        "users": len(users),
        "corridors": 1,
        "stations": len(station_map),
        "sections": len(section_map),
        "routes": 2,
        "trains": len(trains),
        "assets": len(assets),
        "resources": len(res_specs),
        "tasks": len(task_specs),
        "blocks": len(block_specs),
        "scenarios": len(scen_specs),
    }


def main():
    parser = argparse.ArgumentParser(description="Seed RailSync simulated demo data.")
    parser.add_argument(
        "--planner-only",
        action="store_true",
        help="Seed simulated data and disable other seeded demo accounts.",
    )
    args = parser.parse_args()

    db = SessionLocal()
    try:
        planner_only = {"planner@railsync.demo"} if args.planner_only else None
        counts = seed_database(db, demo_user_emails=planner_only)
        print("Successfully seeded RailSync database:")
        for k, v in counts.items():
            print(f"  - {k}: {v}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
