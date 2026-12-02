-- Run only against the frozen input snapshot, before collecting any live data.
-- Fail the command if input counts, eligible populations or headline KPIs differ.
DO $$
DECLARE
    actual jsonb;
    expected constant jsonb := '{
      "forecast_files": 44, "observation_files": 961, "json_pages": 2,
      "fact_rows": 528, "temperature_rows": 384,
      "precipitation_rows": 317, "phenomenon_rows": 316,
      "temperature_mae": 1.08, "precipitation_accuracy": 81.70,
      "phenomenon_accuracy": 58.86
    }'::jsonb;
    historical_comparisons integer;
BEGIN
    SELECT jsonb_build_object(
        'forecast_files', (SELECT count(*) FROM bronze.raw_forecasts),
        'observation_files', (SELECT count(*) FROM bronze.raw_observations),
        'json_pages', (SELECT count(*) FROM bronze.raw_historical_observations),
        'fact_rows', count(*),
        'temperature_rows', count(*) FILTER (WHERE is_temperature_eligible),
        'precipitation_rows', count(*) FILTER (WHERE is_precipitation_eligible),
        'phenomenon_rows', count(*) FILTER (WHERE is_phenomenon_eligible),
        'temperature_mae', round(avg(absolute_error) FILTER (WHERE is_temperature_eligible), 2),
        'precipitation_accuracy', round(100.0 * count(*) FILTER (
            WHERE is_precipitation_eligible AND precipitation_match
        ) / nullif(count(*) FILTER (WHERE is_precipitation_eligible), 0), 2),
        'phenomenon_accuracy', round(100.0 * count(*) FILTER (
            WHERE is_phenomenon_eligible AND phenomenon_match
        ) / nullif(count(*) FILTER (WHERE is_phenomenon_eligible), 0), 2)
    ) INTO actual
    FROM public_gold.fact_forecast_accuracy;

    IF actual IS DISTINCT FROM expected THEN
        RAISE EXCEPTION 'Frozen-reference check failed. Expected %, got %', expected, actual;
    END IF;

    SELECT count(*) INTO historical_comparisons
    FROM public_gold.fact_forecast_accuracy f
    JOIN public_gold.dim_station s ON s.station_key = f.station_key
    WHERE f.is_temperature_eligible
      AND EXISTS (
        SELECT 1 FROM public_silver.int_unified_observations o
        WHERE o.observation_source = 'historical_json'
          AND o.station_name = s.station_name
          AND o.temperature = f.observed_temperature
          AND o.observation_timestamp_utc >= f.period_start_utc
          AND o.observation_timestamp_utc < f.period_end_utc
      );
    IF historical_comparisons <> 230 THEN
        RAISE EXCEPTION 'Expected 230 JSON-supported temperature comparisons; got %', historical_comparisons;
    END IF;
    RAISE NOTICE 'PASS: frozen-reference counts and all three KPIs match; JSON supports % comparisons', historical_comparisons;
END $$;
