# FlightOps Intelligence

An end-to-end data project on US flight operations: ingest public aviation data, model it in a medallion architecture on Snowflake, and build analytics and a delay-risk model on top.

**Status:** work in progress. BTS flight history is ingesting into the bronze layer; weather, live traffic and delay-status sources are next.

## Goals

1. **Airport Operations Board:** live traffic, FAA delay status, and weather/flight category per airport.
2. **Delay-Risk Predictor:** probability that a flight departs more than 15 minutes late or is cancelled (BTS history joined to historical METAR weather).
3. **Root-cause analytics:** carrier, weather, NAS and late-aircraft delay causes by hub and by month.
4. **Disruption alerts (stretch):** notify when a hub's weather deteriorates and the FAA reports a delay program.

## Data sources

| Source | Content | Load type | Status |
|---|---|---|---|
| BTS On-Time Performance | US flight-level delays, cancellations, cause codes | Monthly batch backfill | Ingesting |
| Iowa Environmental Mesonet (IEM) METAR archive | Historical airport weather observations | One-time backfill | Planned |
| NOAA Aviation Weather (METAR/TAF) | Current weather and forecasts | Poller | Planned |
| FAA NAS Status | Airport delays, ground stops | Poller, every 15 minutes | Built |
| OpenSky Network | Live aircraft positions | Poller | Planned |

Pollers only see "now", so they must run continuously to build history. Batch sources can be backfilled at any time.

## Architecture

```
Sources -> Python ingestion -> S3 (raw files) -> Snowflake stage -> COPY INTO -> BRONZE
                                                                                   |
                                                           dbt: SILVER (clean) -> GOLD (marts)
                                                                                   |
                                                        ML model / dashboard / alerts
```

- **Bronze:** raw, append-only. Every row records which file it came from and when it was loaded.
- **Silver:** typed, de-duplicated (latest version of each record wins).
- **Gold:** marts for the dashboard and the model.

### Design rules

- Loads are **incremental**: the ingestion script skips months already in S3, and `COPY INTO` skips files Snowflake has already loaded.
- Loads are **idempotent**: re-running a step does not create duplicates.
- Revised source data is kept as a new versioned file; silver selects the latest version.
- Each of us develops in a personal schema (`DEV_<NAME>`) and promotes working scripts to the shared `BRONZE`, `SILVER` and `GOLD` schemas.

## Tech stack

Python, SQL, Snowflake, AWS S3, dbt (planned), Airflow (planned), Streamlit (planned), GitHub.

## Repository structure

```
ingestion/    Python scripts that fetch data and land it in S3
snowflake/    SQL scripts, run in numeric order (roles, schemas, stage, bronze tables)
docs/         Setup notes and design decisions
```

## Getting started

### 1. Snowflake setup
Run the scripts in `snowflake/` in numeric order as an account admin: warehouse and roles, database and schemas, storage integration, and external stage. User-creation scripts with real names or passwords are kept out of Git (see `.gitignore`); `02_users_grants.example.sql` is a template.

### 2. Ingest BTS data

```
pip install -r ingestion/requirements.txt

# Save files locally in the same folder layout as S3 (no AWS needed)
python ingestion/bts_to_s3.py --start 2026-01 --end 2026-08 --dry-run

# Upload straight to S3
python ingestion/bts_to_s3.py --start 2026-01 --end 2026-08 --bucket <your-bucket>
```

AWS credentials come from the standard AWS credential chain (environment variables, a named profile, or SSO). Never commit keys. Months already present are skipped, and months BTS has not published yet are reported and skipped.

### 3. Load into Snowflake
Run `snowflake/05_bronze_bts.sql`. It creates the file format and `BRONZE.BTS_ONTIME_RAW`, then runs `COPY INTO` from the S3 stage. Re-running it loads only new files.

### 4. Collect FAA status

```
python ingestion/faa_to_s3.py
```

Saves the current FAA airport status to S3. On `main`, GitHub Actions runs it every 15 minutes.

### More details

- [FAA status poller](docs/faa_poller.md)
- [BTS refresh job](docs/bts_refresh_job.md)
- [BTS load into Snowflake](docs/BTS_data_ingestion_guide.md)
- [S3 to Snowflake setup](docs/s3_snowflake_setup.md)

## Workflow

- `main` holds working code only; `dev` is the integration branch.
- Work on `feature/<name>-<task>` branches off `dev` and merge through pull requests with a review.
- No secrets, keys or credentials in the repository.

## Roadmap

- [x] Snowflake roles, warehouse, schemas
- [x] S3 to Snowflake connection (storage integration and stage)
- [x] BTS ingestion script and bronze load
- [ ] Source and ingestion metadata columns in bronze
- [ ] Backfill 2024 onwards
- [ ] METAR weather (historical and live)
- [x] FAA NAS status poller (S3 bronze)
- [ ] FAA NAS status load into Snowflake
- [ ] OpenSky poller
- [ ] dbt models (silver, gold) with tests
- [ ] Airflow orchestration and pipeline monitoring
- [ ] Delay-risk model and root-cause analytics
- [ ] Airport Operations Board and alerts

## Known limitations

- Free sources have no future flight schedules, so the predictor is a "what-if" scorer (airline, route, hour, weather), not a forecast of specific upcoming flights.
- BTS delay-cause fields are only populated for flights delayed 15 minutes or more.
- OpenSky has no free history, so live traffic data builds up only from the day polling starts.

## Authors

Ishita Choudhary and Olena Glod.
