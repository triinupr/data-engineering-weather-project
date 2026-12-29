# Weather Forecast Accuracy – Data Engineering Project

University of Tartu · Group 12 · Gailin Savi, Eliise Saskia Ševtšenko, Karoliine Inselberg and Triinu Prants

We evaluate Estonian weather forecasts against observations to identify where and when predictions are most accurate. The results are intended for the Estonian Environment Agency, forecasting services and weather-dependent organisations. The project takes XML forecast and observation feeds and historical JSON observations through Airflow, PostgreSQL and dbt into a dimensional model and finally an interactive Streamlit dashboard.

## Dashboard

**Open [http://localhost:8501](http://localhost:8501)** after starting the dashboard (see [setup and reproduction](#setup-and-reproduction)).

The dashboard focuses on three of our original business questions:

- **Q1:** How accurately do weather forecasts predict the observed temperature?
- **Q2:** Does temperature forecast accuracy differ between daytime and nighttime?
- **Q3:** Which forecast locations have the highest and lowest temperature forecast errors?

These questions identify periods and locations where forecast errors are relatively large. We chose Streamlit, introduced in course practicals, over the originally proposed Superset because the application can be version-controlled and run in the existing Compose environment without a separate BI metadata database.

The dashboard displays:

- Overall temperature MAE in °C, the number of eligible comparisons and coverage. The MAE formula, numerator and denominator update with the filters.
- Day/night and location MAE bar charts with comparison counts and a shared zero-based scale.
- A forecasted versus observed temperature timeline for a selected location, with separate daytime maximum and nighttime minimum panels.

The date range, location and period filters combine by intersection and affect the headline values and all three visualisations. The timeline's additional location selector only affects that chart. For a readable time series, the timeline uses the latest eligible forecast snapshot for each location/date/period (retrieval timestamp, then fact key as tie-breaker), whereas the MAE uses **all eligible snapshots**. Missing eligible dates break the lines; observations are period extrema from hourly samples, not instantaneous readings. Tooltips show the station, temperatures, error and retrieval time.

The [Streamlit application](dashboard/app.py) reads the Gold tables directly through [comparisons.sql](dashboard/queries/comparisons.sql) and [dashboard_data.py](dashboard/dashboard_data.py). It obtains a read-only transaction and shared warehouse lock, so it does not read inconsistent dimensions during a refresh. It reports the loaded forecast date range and latest retrieval timestamp.

### Key findings (frozen reference)

| Selection | MAE (°C) | Eligible comparisons |
|---|---:|---:|
| All locations and periods | 1.08 | 384 of 528 |
| Day | 0.82 | 192 |
| Night | 1.35 | 192 |

Daytime forecasts were more accurate in this sample (0.53 °C lower MAE). The largest geographical MAE was Jõhvi (1.19 °C) and the smallest was Pärnu (0.93 °C), with 64 eligible comparisons at each location. Overall, 72.7% of the fact rows were eligible for temperature analysis. These are descriptive findings for the frozen autumn sample, not conclusions about seasonal accuracy or causal geographical differences.

**Evidence:** [dashboard verification](results/dashboard_verification.txt), [dashboard unit tests](results/dashboard_unit_tests.txt), [analytical query results](results/analytical_queries.txt).

### Dashboard screenshots

**MAE calculation and day/night comparison.** Five locations (all except Kuressaare), both periods: 320 eligible comparisons out of 440 fact rows, with MAE 1.07 °C. The formula expands to show the actual numerator and denominator for the active filters.

![Dashboard overview showing the MAE calculation and day/night comparison](results/dashboard_overview.png)

**Temperature timeline.** Forecasted and observed temperatures for Türi, with separate day and night panels and 31 eligible dates in each. The tooltip shows the temperatures, absolute error and forecast retrieval timestamp.

![Forecasted and observed daytime maxima and nighttime minima for Türi](results/dashboard_timeline.png)

**Interactive filtering.** Selecting Harku, Tartu and Pärnu and only the Day period changes the overall MAE to 0.77 °C (96 eligible comparisons out of 132 fact rows) and updates both MAE charts. These filtered screenshots are examples; the full-dataset reference values are shown above.

![Dashboard filtered to three locations and daytime forecasts](results/dashboard_filtered.png)

## Setup and reproduction

### Prerequisites and quick start

Install Git and Docker Desktop (or Docker Engine with Compose). Start Docker. No host Python installation is needed for the pipeline or dashboard. The commands below use Bash/zsh (or WSL on Windows).

If the desired Gold data already exists, use the same Compose project name and data configuration as the warehouse:

```bash
docker compose --profile dashboard up -d --build dashboard
docker compose ps dashboard
```

Open [the dashboard](http://localhost:8501). If the Gold tables are not populated, follow the frozen replay below.

### Fresh clone: reproduce the submitted dataset

```bash
git clone https://github.com/triinupr/data-engineering-weather-project.git
cd data-engineering-weather-project
mkdir -p data/reproduction
```

Download the [frozen XML/JSON reproduction archive](https://drive.google.com/file/d/1PMQUPXyfPSRfnXqxsYyxYKBwGXJ-2bS2/view) into `data/reproduction/weather-inputs-2026-11-12-with-october-json.tar.gz`. It contains 44 forecast XML files, 961 observation XML files through 12 November 2026 and two historical JSON pages (19,200 October 2026 temperature metric records). No new API calls are needed. The original XML examples are available in [data/sample/](data/sample/), but are not the complete analytical dataset.

Verify the archive SHA-256:

```bash
shasum -a 256 data/reproduction/weather-inputs-2026-11-12-with-october-json.tar.gz
```

Expected hash (Linux alternative: `sha256sum`):

```text
9020794f374594b172238b20b1e9e7a559a19a0a359ca89382ddb2d5eabce69c
```

Use a **new, empty** data directory and an unused Compose project name to avoid contaminating the frozen reference with existing forecasts or observations. The names below are examples; choose different names if these already contain other data.

```bash
mkdir -p data/reproduction/project3-frozen
tar -xzf data/reproduction/weather-inputs-2026-11-12-with-october-json.tar.gz \
  -C data/reproduction/project3-frozen

export COMPOSE_PROJECT_NAME=weather-project3
export WEATHER_DATA_DIR=./data/reproduction/project3-frozen/data
export AIRFLOW_WEB_PORT=8083
export PGADMIN_PORT=5053

docker compose up -d postgres
docker compose run --rm airflow-init
docker compose up -d airflow-scheduler

# Verify all 1,007 archived input files against the frozen manifest.
docker compose exec -T airflow-scheduler python /app/src/verify_reproduction_inputs.py \
  < results/reproduction_manifest.json

# Load Bronze, build/test dbt and export the warehouse schema.
docker compose exec -T airflow-scheduler airflow dags test weather_rebuild_from_raw

# Check all three KPIs, counts and the historical JSON contribution.
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U airflow -d airflow \
  < sql/verify_reference_results.sql

docker compose --profile dashboard up -d --build dashboard
docker compose ps
```

Keep these environment settings in the same terminal for subsequent commands. New live DAGs start paused; keep them paused for exact reproduction. The dashboard should show forecast dates 3 October–11 November 2026, 528 fact rows and MAE 1.08 °C. See the [reproduction manifest](results/reproduction_manifest.json), [input verification](results/dashboard_input_verification.txt) and [reference checks](results/reference_checks.txt).

Optionally start the Airflow web UI and pgAdmin:

```bash
docker compose up -d airflow-webserver pgadmin
```

| Service | Default address | Local credentials |
|---|---|---|
| Streamlit | http://localhost:8501 | None; localhost only |
| Airflow | http://localhost:8080 | `admin` / `admin` |
| pgAdmin | http://localhost:5051 | `admin@example.com` / `admin` |
| PostgreSQL (inside Compose) | `postgres:5432`, database `airflow` | `airflow` / `airflow` |

Airflow and pgAdmin use the overridden ports 8083 and 5053 in the reproduction example. PostgreSQL is not published to a host port. Use host `postgres` when adding the server in pgAdmin. On Linux, if needed, make the mounted data and dbt directories writable by Airflow's container user (UID 50000), rather than making the entire repository world-writable.

### Configuration and dependencies

The [Compose file](docker-compose.yml) uses PostgreSQL 16, Airflow 2.10.5 (Python 3.12), dbt Core 1.10.15 and dbt-postgres 1.9.1 in an isolated Airflow environment. Streamlit 1.64.0, pandas, psycopg and Altair are pinned in [dashboard/requirements.txt](dashboard/requirements.txt). See also [Dockerfile.airflow](Dockerfile.airflow), [Dockerfile.dbt](Dockerfile.dbt) and [dbt/profiles.yml](dbt/profiles.yml).

| Variable | Default | Purpose |
|---|---|---|
| `COMPOSE_PROJECT_NAME` | Repository directory name | Isolate database volumes and services |
| `WEATHER_DATA_DIR` | `./data` | Host raw-data directory |
| `AIRFLOW_WEB_PORT`, `PGADMIN_PORT`, `DASHBOARD_PORT` | `8080`, `5051`, `8501` | Host ports |
| `DASHBOARD_DB_NAME`, `DASHBOARD_DB_USER`, `DASHBOARD_DB_PASSWORD` | `airflow` | Streamlit connection credentials |
| `RAW_DATA_DIR` | `/app/data/raw` | Loader input directory |
| `POSTGRES_CONN_STR` | `postgresql://airflow:airflow@postgres:5432/airflow` | Bronze loader and lock |
| `DBT_HOST`, `DBT_PORT` | `postgres`, `5432` | dbt connection |
| `DBT_USER`, `DBT_PASSWORD`, `DBT_DATABASE` | `airflow` | dbt connection credentials |
| `DBT_PROJECT_DIR`, `DBT_PROFILES_DIR` | `/app/dbt/weather_transformations`, `/app/dbt` | dbt files in container |
| `DBT_BIN` | `/opt/airflow/dbt-venv/bin/dbt` | Isolated dbt executable |
| `PG_DUMP_BIN` | `/usr/lib/postgresql/16/bin/pg_dump` | Version-matched schema exporter |
| `HISTORICAL_OBSERVATIONS_URL` | `https://keskkonnaandmed.envir.ee/f_kliima_tund` | Historical API |

The database credentials are local course defaults, not production credentials. For an alternative deployment, update literal credentials in Compose consistently for PostgreSQL, Airflow, dbt and the dashboard. The dashboard is bound to localhost, not a public authenticated service.

## Architecture and data sources

```mermaid
flowchart LR
    F[Forecast XML] --> I[Airflow collection]
    O[Observation XML] --> I
    H[Historical JSON] --> I
    I --> R[Raw file archive]
    R --> B[Bronze XML and JSONB]
    B --> S[dbt Silver and intermediate]
    S --> G[Gold fact and dimensions]
    G --> Q[Analytical SQL]
    G --> D[Streamlit dashboard]
```

| Source | Acquisition | Purpose |
|---|---|---|
| [Estonian Weather Service forecast XML](https://ilmateenistus.ee/ilma_andmed/xml/forecast.php?lang=eng) | Daily at 13:00 Europe/Tallinn | Forecast snapshots |
| [Estonian Weather Service observation XML](https://ilmateenistus.ee/ilma_andmed/xml/observations.php) | Hourly at minute 5 | Station measurements and metadata |
| [Environment Portal historical JSON](https://keskkonnaandmed.envir.ee/f_kliima_tund) | Manual month parameter | Historical hourly air temperature (TA) |

Raw API responses are archived under `data/raw/` and excluded from Git. PostgreSQL provides native XML/XPath and JSONB support, relational joins and transactions in the existing Compose environment; full Gold rebuilds are reasonable at the present scale.

| Layer | PostgreSQL schema | Contents |
|---|---|---|
| Bronze | `bronze` | Raw forecast XML, observations XML and historical JSONB |
| Silver | `public_silver` | XML/JSON extraction and unified station-hour observations |
| Intermediate | `public` | Forecast selection, station mapping and period aggregation |
| Gold | `public_gold` | `fact_forecast_accuracy` and five dimensions |
| Station history | `snapshots` | WMO-code check snapshot |

dbt uses its default schema naming convention; the empty `silver` and `gold` schemas created by the loader are not the analytical tables.

### Airflow orchestration, refresh and live collection

| DAG | Schedule (Europe/Tallinn) | Task order |
|---|---|---|
| `weather_observations_hourly` | `5 * * * *` | collect_observations → refresh_warehouse |
| `weather_forecast_daily` | `0 13 * * *` | collect_forecast → refresh_warehouse |
| `weather_historical_month` | Manual: year, month | collect_historical_json → refresh_warehouse |
| `weather_rebuild_from_raw` | Manual: no API calls | refresh_warehouse |

[DAG definitions](dags/) invoke [refresh_warehouse.py](src/refresh_warehouse.py), which serialises Bronze loading, dbt build/tests, documentation generation and schema export under a PostgreSQL advisory lock. Failed tasks retry twice; each DAG allows one active run. Live ingest retries reuse atomically archived responses for the same run identifier, and unique filenames with `ON CONFLICT DO NOTHING` make Bronze loading idempotent. Catch-up is disabled because live endpoints cannot retrieve historical forecasts.

To refresh Gold from archived data (without requesting new measurements):

```bash
docker compose exec -T airflow-scheduler airflow dags test weather_rebuild_from_raw
```

After a successful refresh, use **Refresh warehouse data** in the dashboard sidebar. Its query cache also expires after 60 seconds; subsequent interactions reload from Gold. To collect new live data, use a separate working Compose project and data directory, initialise it as above, and enable its schedules:

```bash
docker compose exec airflow-scheduler airflow dags unpause weather_observations_hourly
docker compose exec airflow-scheduler airflow dags unpause weather_forecast_daily
```

Manual triggering of a live DAG retrieves current data, not the logical date's historical data. Existing DAG pause state persists in the database. Stop services with `docker compose stop` or `docker compose down` (without `-v`); preserve the database and input archives.

### Historical JSON – extra credit B

The historical DAG retrieves all pages for a selected month, validates the TA records and publishes the original JSON arrays only after every page succeeds. For example, on a working project (not the frozen reference):

```bash
docker compose exec airflow-scheduler airflow dags trigger weather_historical_month \
  --conf '{"year":2026,"month":10}'
```

Repeating an archived month reuses the existing files; copy only complete month archives. Bronze stores JSONB, retaining source structure with flexibility at the cost of SQL extraction, casting and validation. dbt expands arrays, types fields, deduplicates UTC station-hours and prefers non-null historical temperatures over overlapping XML temperatures. XML remains the measurement source for precipitation and phenomena.

The frozen reference includes 18,600 selected historical station-hours and 230 eligible temperature forecast comparisons supported by historical JSON (MAE 1.097 °C). See [ingestion code](src/ingest.py), [historical staging model](dbt/weather_transformations/models/staging/stg_historical_observations.sql), [extra-credit SQL](sql/extra_credit_b.sql) and [results](results/extra_credit_b.txt).

### dbt model and lineage

```mermaid
flowchart TD
    BXML[Bronze XML] --> SF[stg_forecasts]
    BXML --> SO[stg_observations]
    BXML --> SM[stg_station_metadata]
    SM --> SS[station_snapshot]
    BJSON[Bronze JSONB] --> SH[stg_historical_observations]
    SO --> U[int_unified_observations]
    SH --> U
    U --> IO[int_observations]
    IO --> ID[int_daily_observations]
    SF --> IF[int_latest_forecasts]
    SF --> D[Date, period and forecast location dimensions]
    SS --> DS[dim_station]
    SF --> DP[dim_weather_phenomenon]
    SO --> DP
    IF --> FACT[fact_forecast_accuracy]
    ID --> FACT
    D --> FACT
    DS --> FACT
    DP --> FACT
```

The Gold fact grain is one forecast snapshot × forecast date × Day/Night period × forecast location, linked to a mapped observation station when available. Dimensions: date, period, forecast location, station and weather phenomenon. Despite its name, `int_latest_forecasts` retains all snapshots. The Gold fact has KPI-specific eligibility flags, observation counts and error/match fields. The station check snapshot records WMO-code changes using the latest observation timestamp and filename; station versions are selected as of the period start (earliest known version for older archived periods). This is processing-time history, not a reconstruction of past changes.

See the [dbt project](dbt/weather_transformations/), [data tests](dbt/weather_transformations/tests/), [unit tests](dbt/weather_transformations/models/kpi_unit_tests.yml) and [Gold model documentation](dbt/weather_transformations/models/marts/schema.yml).

For manual diagnosis (pause live DAGs first, as the manual commands do not acquire the shared refresh lock):

```bash
docker compose run --rm dbt dbt debug --project-dir /app/dbt/weather_transformations
docker compose run --rm dbt dbt build --project-dir /app/dbt/weather_transformations
docker compose run --rm dbt dbt docs generate --project-dir /app/dbt/weather_transformations
docker compose run --rm -p 8081:8081 dbt dbt docs serve \
  --project-dir /app/dbt/weather_transformations --host 0.0.0.0 --port 8081
```

The dbt catalog/lineage opens at http://localhost:8081. The schema-only [warehouse DDL](sql/warehouse_schema.sql) was exported using PostgreSQL 16 and [successfully restored](results/schema_restore.txt) on 2 December 2026. A refresh writes the current export to `dbt/weather_transformations/target/warehouse_schema.sql`; regenerate the committed DDL with `bash scripts/export_schema.sh`. dbt remains the source of the model.

## Analytical method and results

### KPI definitions

For every KPI, N is the number of eligible rows for that particular metric. Eligibility requires a prospective forecast, completed period, mapped station and complete hourly measurement coverage. Ineligible measurements are excluded, not counted as matches or zero errors; with no eligible rows the KPI is undefined.

| KPI | Formula | Frozen result |
|---|---|---|
| Temperature MAE (°C) | SUM(ABS(forecast_temperature − observed_temperature)) / N_temperature | 1.08 °C (384) |
| Precipitation occurrence accuracy (%) | 100 × number of true precipitation matches / N_precipitation | 81.70% (317) |
| Weather phenomenon accuracy (%) | 100 × number of true phenomenon matches / N_phenomenon | 58.86% (316) |

Day is assumed to be 06:00–18:00 and Night the preceding 18:00–06:00, Europe/Tallinn. Observed temperature is the maximum hourly sample for Day and minimum for Night. Expected coverage is computed from UTC period boundaries (normally 12 hours, 11 or 13 on daylight-saving transition nights); the UTC hour key preserves repeated autumn hours.

Precipitation occurrence compares the forecast phenomenon category's precipitation indicator with whether observed period precipitation exceeds 0 mm (measurements cover the preceding hour). Phenomenon accuracy compares broad forecast categories against the most frequent recognised observed category, with alphabetical tie-breaking. Unknown categories and missing data are excluded from the relevant KPI. Missing precipitation and phenomena at Kuressaare linn therefore do not become dry weather or correct predictions.

### Results by location

| Forecast location | Observation station | MAE (°C) | N |
|---|---|---:|---:|
| Jõhvi | Jõhvi | 1.19 | 64 |
| Türi | Türi | 1.17 | 64 |
| Kuressaare | Kuressaare linn | 1.16 | 64 |
| Tartu | Tartu-Tõravere | 1.05 | 64 |
| Harku | Tallinn-Harku | 1.00 | 64 |
| Pärnu | Pärnu | 0.93 | 64 |

Mapping is implemented in [int_observations.sql](dbt/weather_transformations/models/intermediate/int_observations.sql). Unmapped/incomplete fact rows remain available for coverage analysis but are not included in the applicable accuracy calculation.

### All business questions

The dashboard focuses on Q1, Q2 and Q3; [analytical_queries.sql](sql/analytical_queries.sql) and [saved results](results/analytical_queries.txt) address every question.

| Question | Frozen finding |
|---|---|
| Q1. Overall temperature accuracy? | MAE 1.08 °C (384 comparisons). |
| Q2. Day vs Night? | Day 0.82 °C vs Night 1.35 °C, 192 each. |
| Q3. Geographical differences? | Jõhvi highest and Pärnu lowest MAE; range 0.26 °C. |
| Q4. Monthly/seasonal variation? | October 1.12 °C (276), November 1.00 °C (108); only autumn data. |
| Q5. Weather conditions with greatest errors? | Fog/mist 1.98 °C (4), Clear 1.19 °C (71), Rain 1.02 °C (41), Cloudy 1.01 °C (200). |
| Q6. Systematic bias? | 63.28% underestimated, 31.51% overestimated, 5.21% exact; mean signed error −0.40 °C. |
| Q7. Precipitation occurrence accuracy? | 259/317 correct (81.70%); not precipitation amount accuracy. |
| Q8. Phenomenon accuracy? | 186/316 correct (58.86%); broad categories, not exact descriptions. |

Q7 and Q8 were added after Project 1 feedback to cover the existing precipitation and phenomenon KPIs. The original three KPIs and star-schema grain were retained. Project 2 implemented the warehouse and historical JSON integration; Project 3 added the dashboard without changing the model.

**Limitations:** the sample covers only October and November; the period boundaries are assumptions and hourly measurements may miss actual extrema. Multiple eligible forecasts can refer to the same period. Small subgroups (e.g. fog/mist) and different weather conditions limit comparisons. Full Gold refreshes, changing surrogate keys, combined Airflow subtasks and incomplete measurement-level provenance are future scalability and monitoring improvements.

## Verification and reproducibility evidence

Run the dashboard verification inside the running Streamlit container on the frozen warehouse:

```bash
set -o pipefail
docker compose exec -T dashboard python verify_dashboard.py --frozen \
  | tee results/dashboard_verification.txt
```

The verifier independently compares Python calculations with [reconcile.sql](dashboard/queries/reconcile.sql) and [timeline.sql](dashboard/queries/timeline.sql), preserving fact grain and checking headline/period/location MAE, eligible denominators, actual forecast/observation pairs, date, Day, Pärnu, combined and empty selections. Omit `--frozen` for newer data. The [saved verification](results/dashboard_verification.txt) confirms 528 fact rows, all frozen KPIs used by the dashboard and 372 distinct latest eligible timeline pairs. The [initial extended-warehouse check](results/dashboard_verification_extended.txt) had 540 rows due to later test inputs; a clean replay restored the exact reference.

Run the nine dashboard unit tests and the sixteen existing Python tests (the latter need Python 3.12 and `requests`):

```bash
python3 -m unittest discover -s dashboard/tests -v
python3 -m unittest discover -s tests -v
```

Or run the dashboard tests without host Python: `docker compose exec -T dashboard python -m unittest discover -s tests -v`.

With the frozen data restored and recurring DAGs paused, run the full pipeline replay/idempotence check and, if needed, regenerate the analytical and extra-credit query output:

```bash
bash scripts/verify_pipeline.sh
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -a -U airflow -d airflow \
  < sql/analytical_queries.sql > results/analytical_queries.txt
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U airflow -d airflow \
  < sql/extra_credit_b.sql > results/extra_credit_b.txt
```

Evidence: [final pipeline verification](results/final_verification.txt), [forecast DAG](results/dag_forecast_daily.txt), [observation DAG](results/dag_observations_hourly.txt), [historical DAG](results/dag_historical_month.txt), [frozen-reference checks](results/reference_checks.txt), [schema restore](results/schema_restore.txt), [dashboard SQL and filter checks](results/dashboard_verification.txt), [dashboard unit tests](results/dashboard_unit_tests.txt).

## Team and submission

Project 3 was a shared effort, with all members contributing across the dashboard, verification, presentation/poster and retrospective.

| Group member | Project 3 role | Contribution |
|---|---|---:|
| Gailin Savi | Shared project responsibilities | 25% |
| Eliise Saskia Ševtšenko | Shared project responsibilities | 25% |
| Karoliine Inselberg | Shared project responsibilities | 25% |
| Triinu Prants | Shared project responsibilities | 25% |
| **Total** | | **100%** |

**Submitted revision:** identify the final committed version in the submission using its Git hash (`git rev-parse HEAD`) or a Git tag. Raw inputs and generated dbt artifacts are excluded from Git; the frozen archive and checksum above allow them to be reproduced.
