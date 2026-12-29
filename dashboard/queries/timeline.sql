-- Independently select the latest eligible forecast snapshot for each
-- forecast date, location and period, for reconciling the timeline.
-- This is intentionally a different grain from the all-snapshots MAE.
SELECT DISTINCT ON (l.location_name, d.full_date, p.period_name)
    f.accuracy_key,
    d.full_date AS forecast_date,
    l.location_name,
    p.period_name,
    f.retrieved_at,
    f.forecast_temperature,
    f.observed_temperature,
    f.absolute_error
FROM public_gold.fact_forecast_accuracy AS f
JOIN public_gold.dim_date AS d ON f.date_key = d.date_key
JOIN public_gold.dim_period AS p ON f.period_key = p.period_key
JOIN public_gold.dim_forecast_location AS l ON f.location_key = l.location_key
WHERE f.is_temperature_eligible
  AND (%(start)s::date IS NULL OR d.full_date >= %(start)s::date)
  AND (%(end)s::date IS NULL OR d.full_date <= %(end)s::date)
  AND (%(locations)s::text[] IS NULL OR l.location_name = ANY(%(locations)s::text[]))
  AND (%(periods)s::text[] IS NULL OR p.period_name = ANY(%(periods)s::text[]))
ORDER BY l.location_name, d.full_date, p.period_name, f.retrieved_at DESC, f.accuracy_key DESC;
