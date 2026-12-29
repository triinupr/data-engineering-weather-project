-- One row per Gold fact (forecast snapshot x date x period x location).
-- Keep ineligible rows for the coverage count; do not calculate eligibility again.
SELECT
    f.accuracy_key,
    d.full_date AS forecast_date,
    p.period_name,
    l.location_name,
    s.station_name,
    f.retrieved_at,
    f.forecast_temperature,
    f.observed_temperature,
    f.is_temperature_eligible,
    f.absolute_error
FROM public_gold.fact_forecast_accuracy AS f
JOIN public_gold.dim_date AS d ON f.date_key = d.date_key
JOIN public_gold.dim_period AS p ON f.period_key = p.period_key
JOIN public_gold.dim_forecast_location AS l ON f.location_key = l.location_key
LEFT JOIN public_gold.dim_station AS s ON f.station_key = s.station_key
ORDER BY d.full_date, p.period_name, l.location_name, f.retrieved_at, f.accuracy_key;
