"""
Reset demo dataset script:
- Refuses to execute if APP_ENV == 'production'
- Prompts for explicit confirmation or requires '--yes' command-line argument
- Truncates all tables and re-executes seed_demo.py
"""

import sys

from sqlalchemy import text

from app.core.config import settings
from app.core.database import SessionLocal
from scripts.seed_demo import seed_database


def reset_demo(confirm: bool = False):
    if settings.app_env.lower() == "production":
        print("ERROR: Refusing to reset database in PRODUCTION environment!")
        sys.exit(1)

    if not confirm:
        val = input("Are you sure you want to completely wipe and reset the demo database? (yes/no): ")
        if val.strip().lower() != "yes":
            print("Aborted.")
            sys.exit(0)

    db = SessionLocal()
    try:
        print("Truncating tables...")
        # Disable triggers / truncate cascade in postgres
        db.execute(text("TRUNCATE TABLE alerts, scheduling_conflicts, schedule_assignments, schedule_runs, priority_results, maintenance_blocks, maintenance_tasks, resource_availability, resources, assets, train_position_snapshots, train_runs, trains, route_stops, route_edges, routes, railway_sections, stations, corridors, approvals, audit_logs, users, departments, simulation_scenarios RESTART IDENTITY CASCADE;"))
        db.commit()
        print("Tables truncated. Re-seeding...")
        counts = seed_database(db)
        print("Reset complete! Seed counts:")
        for k, v in counts.items():
            print(f"  - {k}: {v}")
    finally:
        db.close()


if __name__ == "__main__":
    force_confirm = "--yes" in sys.argv
    reset_demo(confirm=force_confirm)
