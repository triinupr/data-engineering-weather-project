# Weather Forecast Accuracy – Data Engineering Project

This University of Tartu group project compares Estonian weather forecasts with observations. Team: Gailin Savi, Eliise Saskia Ševtšenko, Karoliine Inselberg and Triinu Prants.

The implementation uses Python, Airflow 2.10.5, PostgreSQL 16 and dbt Core 1.10.15 with dbt-postgres 1.9.1. dbt runs in an isolated Python environment inside Airflow, following the CLI orchestration approach in course practical `04_dbt`.

## Business objective and questions

The objective of this project is to evaluate the accuracy of weather forecasts in Estonia by comparing forecasted weather conditions with corresponding observations.

The results may be useful for the Estonian Environment Agency, weather forecasting services and organisations whose activities depend on reliable weather forecasts, such as those in transportation, agriculture, energy and event planning.

### KPI definitions

| KPI | Explicit formula and comparison | Eligible population |
|---|---|---|
| Temperature MAE (°C) | `SUM(ABS(forecast_temperature - observed_temperature)) / N_temperature`. Observed temperature is the maximum hourly sample for Day or minimum for Night. | Rows with `is_temperature_eligible = true`. |
| Precipitation occurrence accuracy (%) | `100.0 * COUNT(precipitation_match = true) / N_precipitation`, where `precipitation_match` means `forecast_has_precipitation = observed_has_precipitation`. Forecast occurrence comes from the phenomenon category; observed occurrence means the period sum exceeds 0 mm. | Rows with `is_precipitation_eligible = true`. |
| Weather phenomenon accuracy (%) | `100.0 * COUNT(phenomenon_match = true) / N_phenomenon`, where `phenomenon_match` means the forecast category equals the most frequent recognised observed category for the period. Categories, rather than exact descriptions, are compared. | Rows with `is_phenomenon_eligible = true`. |

Each `N` is the number of rows eligible for that KPI. In the formulas, `COUNT(condition = true)` means count only matching rows, implemented in SQL with `COUNT(*) FILTER (WHERE condition)`. A KPI is null when its eligible population is empty. Eligibility requires a prospective forecast, a completed period, a mapped station and complete hourly coverage for the relevant metric; unknown measurements are excluded rather than counted as correct predictions.

### Business questions

1. How accurately do weather forecasts predict the observed temperature?
2. Does forecast accuracy differ between daytime and nighttime forecasts?
3. Which weather stations or geographical areas have the highest and lowest temperature forecast errors?
4. Does temperature forecast accuracy vary by month or season?
5. Under which weather conditions are temperature forecasts least accurate?
6. Are forecast errors systematically biased, for example, are temperatures more often predicted too high or too low?
7. How accurately do weather forecasts predict the occurrence of precipitation?
8. How accurately do weather forecasts predict observed weather phenomena?

Questions 7 and 8 were added based on the feedback received for Project 1, as the original analytical queries only addressed temperature forecast accuracy.


## Sources and layers

| Source | Acquisition | Purpose |
|---|---|---|
| Estonian Weather Service forecast XML | Daily at 13:00, Europe/Tallinn | Forecast snapshots |
| Estonian Weather Service observations XML | Hourly at minute 5, Europe/Tallinn | Live station observations and station metadata |
| Environment Portal `f_kliima_tund` JSON | Manually triggered, one calendar month | Validated hourly air temperatures, metric `TA` |

Raw XML files and complete JSON response pages are archived under `data/raw/` and excluded from Git. `data/sample/` contains the two original XML examples.

| Layer | PostgreSQL location | Contents |
|---|---|---|
| Bronze | `bronze` | `raw_forecasts`, `raw_observations`, `raw_historical_observations` |
| Silver | `public_silver` | XML staging views, JSON extraction and source reconciliation |
| Intermediate | `public` | Existing forecast selection, station mapping and period aggregation views |
| Gold | `public_gold` | `fact_forecast_accuracy` and five dimensions |
| Station history | `snapshots` | `station_snapshot`, using the check strategy on WMO code |

The loader also creates empty `silver` and `gold` schemas. dbt uses its default schema naming convention, so its actual configured Silver/Gold models are in `public_silver` and `public_gold`.

PostgreSQL suits this small batch workload: it provides native XML/XPath and JSONB extraction, joins, window functions, transactions and dbt support in the existing Compose environment. File names uniquely identify Bronze payloads; repeated loading uses `ON CONFLICT DO NOTHING`. Gold tables are rebuilt on refresh, while the station snapshot retains versions. This supports repeated updates at the project’s scale; the Gold fact is not an incremental dbt model.

## Setup

Install Git and Docker Desktop, and start Docker Desktop. No host Python installation is required for the Docker pipeline.

```bash
git clone https://github.com/triinupr/data-engineering-weather-project.git
cd data-engineering-weather-project
mkdir -p data/raw/forecasts data/raw/observations data/raw/historical_observations
docker compose --profile tools build
docker compose up -d postgres
docker compose run --rm airflow-init
docker compose up -d airflow-webserver airflow-scheduler pgadmin
docker compose ps
```

For an existing checkout, start at `mkdir` instead of cloning again. If Linux bind-mount ownership causes a permission error, set the `data/` and `dbt/` directories writable by the container Airflow user (UID 50000); avoid making the whole repository world writable.

| Service | Address | Local course credentials |
|---|---|---|
| Airflow | http://localhost:8080/ | `admin` / `admin` |
| pgAdmin | http://localhost:5051/ | `admin@example.com` / `admin` |
| PostgreSQL, from containers | `postgres:5432`, database `airflow` | `airflow` / `airflow` |

These credentials are for the local course setup. In pgAdmin, register PostgreSQL with host `postgres`, port `5432` and the credentials above. PostgreSQL is not published to a host port.

New recurring DAGs start paused, so saved data can be loaded and tested before enabling collection. The two manual DAGs start unpaused and have no automatic schedule, so explicit triggers can run immediately. Existing DAG pause state is stored in Airflow and is retained during upgrades.

## Reproduce the submitted results from a fresh clone

Download the [frozen XML and JSON input archive](https://drive.google.com/file/d/1PMQUPXyfPSRfnXqxsYyxYKBwGXJ-2bS2/view) from the group's existing raw-data folder. It contains the original 44 forecast XML files and 961 observation XML files through 12 November 2026, plus the exact two October 2026 historical JSON pages (19,200 metric records). No API calls are needed for this replay. The original [XML-only backup](https://drive.google.com/file/d/1FQG3igjCP81006xLxoBE1LJHsqIubI7n/view) remains available separately.

Save the combined archive as `data/reproduction/weather-inputs-2026-11-12-with-october-json.tar.gz`. From the fresh repository root, check its SHA-256 with `shasum -a 256` on macOS, or `sha256sum` on Linux:

```bash
mkdir -p data/reproduction
shasum -a 256 data/reproduction/weather-inputs-2026-11-12-with-october-json.tar.gz
```

Expected SHA-256:

```text
9020794f374594b172238b20b1e9e7a559a19a0a359ca89382ddb2d5eabce69c
```

Extract into the new checkout, where the raw directories are empty:

```bash
tar -xzf data/reproduction/weather-inputs-2026-11-12-with-october-json.tar.gz
```

The archive creates `data/raw/forecasts/`, `data/raw/observations/` and `data/raw/historical_observations/2026_10/`. Run the Docker setup above, leave recurring DAGs paused, then verify every input file and replay:

```bash
docker compose exec -T airflow-scheduler python /app/src/verify_reproduction_inputs.py \
  < results/reproduction_manifest.json
docker compose exec -T airflow-scheduler airflow dags test weather_rebuild_from_raw
```

[results/reproduction_manifest.json](results/reproduction_manifest.json) records all 1,007 input-file hashes, the archive checksum and reference KPI values. Replay runs Bronze loading, dbt snapshots/models/tests, documentation generation and schema export. After success, run the analytical queries below. The reference population has 528 fact rows, including 384 temperature-, 317 precipitation- and 316 phenomenon-eligible comparisons. JSON contributes to 230 temperature comparisons with MAE 1.0969565217391304 °C.

Use a new database volume for this exact reproduction. Overlaying the archive onto a directory or database that already contains additional collections does not remove those inputs. The working archive used during development also contains later observations/forecasts; it is not the frozen reference snapshot. Do not remove existing data to reproduce results: use a separate Compose project and data directory instead:

```bash
mkdir -p data/reproduction/frozen
tar -xzf data/reproduction/weather-inputs-2026-11-12-with-october-json.tar.gz \
  -C data/reproduction/frozen
export COMPOSE_PROJECT_NAME=weather-verification
export WEATHER_DATA_DIR=./data/reproduction/frozen/data
export AIRFLOW_WEB_PORT=8082
export PGADMIN_PORT=5052
```

Then use the setup and replay commands in the same terminal. This creates a separate project database and uses the frozen data, with Airflow at http://localhost:8082/. Keep its collection DAGs paused until reference results have been saved. Start with an unused project name if that verification project already contains other inputs.

## Airflow orchestration

| DAG | Schedule | Task order |
|---|---|---|
| `weather_observations_hourly` | `5 * * * *`, Europe/Tallinn | `collect_observations` → `refresh_warehouse` |
| `weather_forecast_daily` | `0 13 * * *`, Europe/Tallinn | `collect_forecast` → `refresh_warehouse` |
| `weather_historical_month` | Manual; parameters `year`, `month` | `collect_historical_json` → `refresh_warehouse` |
| `weather_rebuild_from_raw` | Manual; no API calls | `refresh_warehouse` |

```mermaid
flowchart TD
    subgraph observations[weather_observations_hourly]
        O[collect_observations] --> OR[refresh_warehouse]
    end
    subgraph forecasts[weather_forecast_daily]
        F[collect_forecast] --> FR[refresh_warehouse]
    end
    subgraph historical[weather_historical_month]
        H[collect_historical_json] --> HR[refresh_warehouse]
    end
    subgraph replay[weather_rebuild_from_raw]
        RR[refresh_warehouse]
    end
```

Each `refresh_warehouse` task calls `src/refresh_warehouse.py`. A PostgreSQL advisory lock serializes its entire Bronze load, dbt build and documentation generation across all four DAGs. This prevents concurrent snapshot updates and conflicting Gold table rebuilds. Each DAG allows one active run and retries failed tasks twice. DAGs use `catchup=False` because live endpoints provide current data and cannot recreate old forecasts.

Enable the two live schedules after replay succeeds:

```bash
docker compose exec airflow-scheduler airflow dags unpause weather_observations_hourly
docker compose exec airflow-scheduler airflow dags unpause weather_forecast_daily
```

Live collection takes a date/time run identifier from Airflow. The actual UTC retrieval timestamp remains first in the filename, so Gailin’s forecast timestamp extraction still works. A retry reuses the saved file for that run identifier without fetching a different live response. Files are published atomically and not overwritten. A manual trigger of a live DAG collects current weather; it does not backfill the trigger’s historical date.

## Historical JSON: extra-credit B

In Airflow, trigger `weather_historical_month` with `year=2026`, `month=10`. October overlaps the saved forecast dataset, so historical measurements can contribute to forecast accuracy. September-only observations cannot by themselves demonstrate a forecast comparison with the October–November backup.

Command-line alternative:

```bash
docker compose exec airflow-scheduler airflow dags trigger weather_historical_month \
  --conf '{"year":2026,"month":10}'
```

The ingestion script filters `TA` (hourly temperature), paginates the API, validates each record and saves the original JSON arrays. It publishes the month directory only after every page succeeds. Empty API responses fail with an explanatory error. Repeating an archived month reuses its files. Existing manually copied month directories are treated as complete archives, so copy complete months only. To ingest a revised version, preserve the original archive outside `data/raw/` before explicitly replacing it; the current loader does not update a payload already loaded under the same file name.

The existing Bronze loader stores JSON pages as JSONB. New dbt models expand response arrays, type selected fields, convert UTC timestamps to local time and select the latest source revision. At an overlapping station/hour, a non-null historical temperature takes priority; a live phenomenon is kept when available. The existing six-station mapping, period aggregation, dimensions and fact then consume the combined observations.

Run the supporting evidence queries and save the actual output after the historical DAG succeeds:

```bash
mkdir -p results
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U airflow -d airflow \
  < sql/extra_credit_b.sql > results/extra_credit_b.txt
```

The fourth query uses `is_temperature_eligible` and the fact's UTC period boundaries, so its count and MAE use the same eligible population. The fourth query must show a positive matched-forecast count to demonstrate JSON contributing to Gold. A successful build with zero historical files is useful for XML replay but does not substantiate the JSON extra-credit claim.

## dbt models and dependencies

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
    SF --> D[Date, period and location dimensions]
    SS --> DS[dim_station]
    SF --> DP[dim_weather_phenomenon]
    SO --> DP
    IF --> FACT[fact_forecast_accuracy]
    ID --> FACT
    D --> FACT
    DS --> FACT
    DP --> FACT
```

The fact grain remains one forecast snapshot × forecast date × Day/Night period × forecast location, linked to a mapped station and observations when available. Dimensions are `dim_date`, `dim_period`, `dim_forecast_location`, `dim_station` and `dim_weather_phenomenon`. `int_latest_forecasts` retains its existing name and preserves snapshots rather than filtering to a single latest forecast.

The fact includes temperature errors, precipitation occurrence indicators and `phenomenon_match`, plus separate observation counts and eligibility flags for all three KPIs. Forecast phenomena come from the individual forecast location. `retrieved_at` is PostgreSQL `TIMESTAMPTZ`, parsed explicitly as UTC; `dim_date.season` is `TEXT` with meteorological seasons. The fact grain is unchanged.

`stg_station_metadata` chooses each selected station's latest observation by its UTC timestamp, then file name, rather than the largest WMO code. Its `source()` dependency and the snapshot's `ref()` expose the complete lineage. The check snapshot records WMO-code changes detected at refresh time. Fact rows select the station version at the observation period's start, using the earliest known version as a baseline for older archived periods. This is processing-time change history; a fresh snapshot does not reconstruct every metadata change that may have occurred before the project began collecting snapshots.

KPI formulas and comparison rules are defined in the business brief above.

If there are no eligible rows, the KPI is undefined (null). Every eligible comparison requires a forecast collected before the period starts, a completed period, a mapped station and complete coverage for that metric. Expected coverage is the number of UTC hours between local period boundaries: normally 12, but 11 or 13 for daylight-saving transition nights. Unknown amounts/descriptions remain null and are excluded from that metric's denominator; a known incorrect prediction remains eligible and counts as a mismatch. Ineligible error and match fields are null.

Precipitation is summed over its measurement intervals: the value reported at 18:00 covers the preceding hour and closes the Day period. Temperature and phenomenon use the hourly point samples. The observed phenomenon category is the most frequent recognised category over the period, independently of the temperature extreme. Category ties use alphabetical order; the representative description within the winning category uses frequency, then alphabetical order. Matching uses broad standardised categories, not exact wording. Unclassified `Other` values do not establish weather/precipitation eligibility. Missing precipitation and phenomena at Kuressaare linn therefore do not become dry weather or successful matches.

The combined observations are materialised in Silver once per refresh. Their UTC hour key preserves both occurrences of the repeated autumn clock hour. The historical JSON source supplies temperature only; precipitation and phenomena remain sourced from XML. Analytical query files and results are maintained separately by the team.

Day is assumed to be 06:00–18:00 and Night the preceding 18:00–06:00, in Estonian local time. These are project assumptions, not verified official forecast-period definitions. The historical source supplies hourly temperature samples, matching the live sample approach; it does not add within-hour maximum/minimum metrics. Only periods with all expected hourly samples are eligible for each metric. Hourly temperature samples still do not capture extrema occurring between samples; this limitation should accompany the reported results.

### Location–station mapping

Forecasts are provided for specific locations, whereas observations are recorded at weather stations. To compare the two datasets, we use a fixed mapping between forecast locations and observation stations.

The mapping is defined in the dbt model [`int_observations.sql`](dbt/weather_transformations/models/intermediate/int_observations.sql). Of the six selected observation stations, three have names that differ from the corresponding forecast location names. For these stations, we use a `CASE` expression to assign the correct forecast location name so that the forecast and observation data can be joined. For the remaining three stations, the names already match and no changes are needed.

The following six location–station pairs are used in the analytical model:

| Forecast location | Observation station |
|---|---|
| Harku | Tallinn-Harku |
| Jõhvi | Jõhvi |
| Kuressaare | Kuressaare linn |
| Pärnu | Pärnu |
| Tartu | Tartu-Tõravere |
| Türi | Türi |

Forecast records without an associated station or sufficient observation data are retained in the fact table but excluded from the relevant KPI calculations.


### Manual dbt commands

Airflow normally runs the complete build. For diagnosis, use the separate tools service:

```bash
docker compose run --rm dbt dbt debug --project-dir /app/dbt/weather_transformations
docker compose run --rm dbt dbt build --project-dir /app/dbt/weather_transformations
docker compose run --rm dbt dbt docs generate --project-dir /app/dbt/weather_transformations
docker compose run --rm --service-ports -p 8081:8081 dbt \
  dbt docs serve --project-dir /app/dbt/weather_transformations --host 0.0.0.0 --port 8081
```

Open http://localhost:8081/ for the dbt catalog and lineage graph. Avoid running manual dbt commands while scheduled DAGs are refreshing the warehouse: the advisory lock is applied by `refresh_warehouse.py`. Generated artifacts are in `dbt/weather_transformations/target/` and excluded by the existing dbt `.gitignore`.

### Warehouse schema DDL

`sql/warehouse_schema.sql` is a schema-only snapshot of the warehouse, regenerated with `pg_dump` 16.16 from PostgreSQL 16.15 and successfully restored into an empty PostgreSQL 16 database during final verification on 2 December 2026. It includes the station-metadata view and excludes Airflow metadata tables. dbt models remain the source for transformations; do not maintain a second handwritten Gold schema.

The Airflow image installs `postgresql-client-16`. The exporter requires a version 16 `pg_dump` and refuses a newer client. A successful Airflow refresh writes the current export to `dbt/weather_transformations/target/warehouse_schema.sql`. To update the committed snapshot from a running warehouse:

```bash
bash scripts/export_schema.sh
```

The correctly named profile is `dbt/profiles.yml`. The original `dbt/profiles` is retained unchanged for reference and is not read by dbt.

## Analytical queries and results

The analytical queries answer the business questions defined in Project 1. Two additional questions were included based on the feedback received, so that all three KPIs are covered.

For the analysis, we use all eligible forecast snapshots instead of only the latest forecast for each period. Each KPI is calculated using its corresponding eligibility flag.

- [Analytical SQL queries](sql/analytical_queries.sql)
- [Full query results](results/analytical_queries.txt)

Both saved analytical and extra-credit query outputs were regenerated from the frozen XML data collected until 12 November 2026 and historical temperature observations for October 2026. The extra-credit output contains 18,600 selected historical station-hours and 128,593 selected live XML station-hours; 230 eligible forecast comparisons use historical temperatures. Later live DAG checks are recorded separately and do not replace these frozen-reference outputs.

### Running the analytical queries

To reproduce the results below, replay the combined frozen XML/JSON archive described above in a new project database. Keep the recurring collection DAGs paused so that new data does not affect the results. After successfully refreshing the warehouse, run the analytical queries from the repository root.

For Bash:

```bash
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -a -U airflow -d airflow \
  < sql/analytical_queries.sql > results/analytical_queries.txt
```

For Windows PowerShell:

```powershell
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

Get-Content .\sql\analytical_queries.sql -Raw -Encoding UTF8 |
    docker compose exec -T -e PGCLIENTENCODING=UTF8 postgres psql -v ON_ERROR_STOP=1 -a -U airflow -d airflow |
    Out-File .\results\analytical_queries.txt -Encoding utf8
```

### Q0. Dataset overview and KPI eligibility

The fact table contains 528 records in total. Of these, 384 can be used to evaluate temperature forecast accuracy, 317 to evaluate precipitation forecast accuracy and 316 to evaluate weather phenomenon forecast accuracy. The number of comparisons differs because not all records meet the eligibility requirements for each KPI.

### Q1. Overall temperature forecast accuracy

Based on 384 comparisons, the mean absolute error (MAE) is 1.08 °C. In other words, the forecasted temperature differs from the observed temperature by an average of 1.08 °C, regardless of the direction of the error.

### Q2. Daytime and nighttime forecast accuracy

The results show that daytime temperature forecasts are more accurate than nighttime forecasts. The MAE is 0.82 °C during the day and 1.35 °C at night. Both results are based on 192 comparisons.

### Q3. Temperature forecast accuracy by location and station

| Forecast location | Observation station | Temperature MAE (°C) | Comparisons |
|---|---|---:|---:|
| Jõhvi | Jõhvi | 1.19 | 64 |
| Türi | Türi | 1.17 | 64 |
| Kuressaare | Kuressaare linn | 1.16 | 64 |
| Tartu | Tartu-Tõravere | 1.05 | 64 |
| Harku | Tallinn-Harku | 1.00 | 64 |
| Pärnu | Pärnu | 0.93 | 64 |

Of the six locations, temperature forecasts are most accurate in Pärnu and least accurate in Jõhvi. However, the difference between the highest and lowest MAE is only 0.26 °C.

There are also three Kuressaare records without an associated station. These records are kept in the fact table but are not included in the accuracy calculations.

### Q4. Monthly and seasonal temperature forecast accuracy

Temperature forecasts were slightly more accurate in November (MAE of 1.00 °C) than in October (MAE of 1.12 °C). However, it should be taken into account that we have considerably more comparisons for October (276) than for November (108).

Since we currently only have forecast data for October and November, we can compare these two months but cannot yet evaluate differences between seasons.

### Q5. Temperature forecast accuracy by weather condition

| Observed weather condition | Temperature MAE (°C) | Comparisons |
|---|---:|---:|
| Fog or mist | 1.98 | 4 |
| Clear | 1.19 | 71 |
| Rain | 1.02 | 41 |
| Cloudy | 1.01 | 200 |

Temperature forecasts are least accurate when fog or mist is observed. However, there are only four comparisons for this weather condition, so it is difficult to draw broader conclusions from this result.

The lowest MAE is observed under cloudy conditions, followed closely by rain. In total, 316 comparisons were used for this analysis, as we only include records eligible for both temperature and weather phenomenon analysis.

### Q6. Temperature forecast bias

The results show that temperatures are more often underestimated (63.28%) than overestimated (31.51%). In 5.21% of the comparisons, the forecasted temperature exactly matches the observed temperature.

The mean signed error is −0.40 °C, which means that temperatures are, on average, forecasted 0.40 °C lower than they actually are. Based on our data, there appears to be a tendency to underestimate temperatures.

### Q7. Precipitation forecast accuracy

Out of 317 comparisons, the presence or absence of precipitation was correctly forecasted in 259 cases, giving an accuracy of 81.70%.

It is important to note that we evaluate whether precipitation occurs, not how accurately the amount of precipitation is predicted.

### Q8. Weather phenomenon forecast accuracy

Out of 316 comparisons, the forecasted and observed weather phenomenon categories matched in 186 cases, giving an accuracy of 58.86%.

The accuracy is lower than for precipitation. However, when evaluating precipitation occurrence, there are only two possible outcomes, whereas weather phenomena are divided into several categories.

### KPI summary

| KPI | Result | Eligible comparisons |
|---|---:|---:|
| Temperature MAE | 1.08 °C | 384 |
| Precipitation occurrence accuracy | 81.70% | 317 |
| Weather phenomenon accuracy | 58.86% | 316 |



## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `WEATHER_DATA_DIR` | `./data` | Host data directory mounted into collection/Airflow containers |
| `AIRFLOW_WEB_PORT`, `PGADMIN_PORT` | `8080`, `5051` | Host ports; can differ for an isolated verification project |
| `PG_DUMP_BIN` | `/usr/lib/postgresql/16/bin/pg_dump` | Version-checked PostgreSQL 16 schema exporter inside Airflow |
| `RAW_DATA_DIR` | `/app/data/raw` | Ingestion and Bronze input directory |
| `POSTGRES_CONN_STR` | `postgresql://airflow:airflow@postgres:5432/airflow` | Bronze loader and warehouse lock |
| `DBT_PROJECT_DIR` | `/app/dbt/weather_transformations` | Project invoked by Airflow |
| `DBT_PROFILES_DIR` | `/app/dbt` | Directory containing `profiles.yml` |
| `DBT_BIN` | `/opt/airflow/dbt-venv/bin/dbt` | Isolated dbt executable in Airflow |
| `DBT_HOST`, `DBT_PORT` | `postgres`, `5432` | dbt connection |
| `DBT_USER`, `DBT_PASSWORD`, `DBT_DATABASE` | `airflow` | dbt connection credentials/database |
| `HISTORICAL_OBSERVATIONS_URL` | `https://keskkonnaandmed.envir.ee/f_kliima_tund` | Historical JSON endpoint |

Compose currently sets the local database values explicitly. For a different deployment, update the Compose environment consistently for PostgreSQL, Airflow metadata, the loader and dbt; setting only a host shell variable does not override a literal Compose value.

## Verification

Offline ingestion regression tests require Python 3.12 and `requests`:

```bash
python3 -m unittest discover -s tests -v
```

With Docker running and the raw archive restored, test replay and idempotency. Pause the recurring collection DAGs during verification so incoming data does not change the row counts between replays:

```bash
bash scripts/verify_pipeline.sh
```