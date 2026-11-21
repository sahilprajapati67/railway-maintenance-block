# 08 --- Data Sources and Simulation Strategy

## 1. Hybrid data policy

RailSync uses public reference data where available and simulated
operational records where internal railway systems are unavailable.

Never imply access to internal government systems unless formal
authorised access has actually been provided.

## 2. Candidate public sources

### 2.1 Open Government Data Platform India

-   Portal: https://www.data.gov.in/
-   Candidate catalogue: Indian Railways Train Time Table.
-   Dataset catalogue example:
    https://jk.data.gov.in/catalog/indian-railways-train-time-table
-   Described contents include train-wise arrival/departure times at
    stations, route, distance, source and destination.
-   Verify the latest download/API availability, update date, schema and
    licence before use.
-   Treat older timetable data as historical/reference only, not current
    operational truth.

### 2.2 OpenStreetMap railway features

-   Data: https://www.openstreetmap.org/
-   Copyright/licence: https://www.openstreetmap.org/copyright
-   Railway features can provide mapped railway ways, stations and
    infrastructure where contributors have mapped them.
-   Data is community-maintained and may be incomplete or not
    operationally authoritative.
-   ODbL attribution/share-alike obligations may apply to derived
    database use. Review the licence before distributing derived
    datasets.

### 2.3 OpenRailwayMap

-   Website: https://www.openrailwaymap.org/
-   API and terms:
    https://wiki.openstreetmap.org/wiki/OpenRailwayMap/API
-   Provides railway-focused map tiles and related railway data based on
    OpenStreetMap.
-   Hosted tile/API services have usage limits and are not guaranteed
    production infrastructure.
-   Follow attribution, caching, request-rate and non-commercial-use
    terms.
-   Do not bulk-download tiles. For a stable demo, prefer a prepared
    local GeoJSON corridor derived from a permitted data extract, with
    source and licence recorded.

### 2.4 Datameet railway data

-   Community repository: https://github.com/datameet/railways
-   Candidate source for station/route reference data.
-   Check repository documentation, data age, source provenance and
    licence.
-   A public community dataset may be outdated; compare station
    names/codes and route geometry with other sources.

### 2.5 Other research datasets

-   Hugging Face and academic repositories may contain train runs,
    historical delays or railway asset imagery.
-   Check dataset card, licence, collection methodology, dates and
    missing values.
-   Do not use a scraper or unofficial API as if it were an official
    real-time railway feed.

## 3. Data availability matrix

  --------------------------------------------------------------------------------------
  Data                    Preferred source                       Project handling
  ----------------------- -------------------------------------- -----------------------
  Station names/codes     Public government/community reference  Import and validate
                          dataset                                

  Station coordinates     OpenStreetMap or verified public       Import with attribution
                          source                                 

  Railway track geometry  OpenStreetMap/OpenRailwayMap-derived   Local GeoJSON corridor
                          data                                   

  Train timetable         OGD catalogue or vetted research       Historical/reference
                          dataset                                schedule

  Actual live train       Not assumed available                  Simulate
  position                                                       

  Maintenance defects     Internal records not assumed public    Simulate

  Asset condition         Internal records not assumed public    Simulate

  Crew/equipment          Internal records not assumed public    Simulate
  availability                                                   

  Block approvals         Internal operational data not assumed  Simulate
                          public                                 

  Traffic forecast        Public historical data if vetted       Derive/simulate
  --------------------------------------------------------------------------------------

## 4. Corridor selection

Choose one manageable corridor for the academic demonstration. Selection
criteria: - Has public station coordinates. - Has railway track geometry
available. - Has a usable timetable sample. - Small enough to render
smoothly. - Contains enough stations/sections for multiple train routes
to overlap. - Dataset licence allows the intended educational
demonstration.

Do not hardcode a corridor merely because it is geographically familiar.
Verify the data first.

## 5. Data ingestion pipeline

1.  Download public source manually or through an allowed API.
2.  Save raw file under `data/raw/` with original filename.
3.  Record source URL, download date, dataset version and licence in
    `data/source_manifest.json`.
4.  Validate schema and required columns.
5.  Normalise station names and codes.
6.  Resolve station coordinates.
7.  Build route stops and ordered track geometry.
8.  Create internal canonical IDs.
9.  Load to PostgreSQL.
10. Generate missing demo-only data.
11. Store provenance for every record.

Do not commit large datasets unless their licence and repository size
are suitable. Do not commit private data.

## 6. Local GeoJSON contract

For each corridor: - `corridor.geojson`: FeatureCollection. - Track
feature properties: `section_code`, `from_station_code`,
`to_station_code`, `track_count`, `source`. - Station features:
`station_code`, `station_name`, `source`. - Coordinate order must be
`[longitude, latitude]`. - Geometry should follow actual mapped rail
lines where possible. - Keep `source_manifest.json` alongside the file.

## 7. Train simulation model

Each simulated train run has: - train identity - route ID - ordered
route edges - departure simulation time - scheduled dwell times - target
speed profile - optional simulated delay events - route progress in
metres

At each simulation tick: 1. Compute elapsed simulation seconds. 2.
Convert speed km/h to metres/second. 3. Advance progress along route
geometry. 4. Apply station dwell and scenario delay events. 5. Resolve
current edge and next station. 6. Emit snapshot with timestamp and
`SIMULATED` provenance.

Use a deterministic random seed for delay events. Provide a fixed demo
scenario so the train movements are repeatable during evaluation.

## 8. Maintenance data generation

Generate plausible demo records with: - department - asset type -
section - defect category - severity - urgency - days overdue - work
duration - required skills/equipment - earliest start/latest finish -
compatibility group where applicable

Avoid using real operational defect details. Use synthetic IDs and
fictional descriptions.

## 9. Simulation scenario pack

Create at least: - `normal_operations` - `peak_traffic` -
`train_delay_disruption` - `resource_shortage` -
`cross_department_shared_block`

Each scenario has a seed and a JSON configuration. Include a reset
command.

## 10. Data quality checks

-   Station code uniqueness.
-   Valid latitude/longitude ranges.
-   Route edges have ordered geometry and positive length.
-   Route stop sequence is monotonic.
-   Train timetable times are parseable and correctly handle midnight
    rollover.
-   Train route geometry is connected within a defined tolerance.
-   No train marker jumps off the route.
-   Task duration is positive.
-   Every maintenance task references valid department, asset and
    section.
-   Provenance fields are present.

## 11. Attribution and UI disclosure

Display source attribution in the map and data information page. Provide
a dataset information drawer with: - dataset name - publisher/provider -
source URL - retrieval date - licence - update date if known -
limitations - whether data is real public reference or simulated

Always show `SIMULATED` for train positions and generated operational
events.
