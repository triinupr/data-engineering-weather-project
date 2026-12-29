-- Independent SQL aggregation for the dashboard's two business questions.
-- The same filters apply to headline KPI and both charts.
-- Retain groups without eligible rows (MAE NULL, n=0).
SELECT
    CASE
        WHEN GROUPING(p.period_name) = 0 THEN 'period'
        WHEN GROUPING(l.location_name) = 0 THEN 'location'
        ELSE 'overall'
    END AS scope,
    COALESCE(p.period_name, l.location_name, 'All') AS label,
    COUNT(*) AS total,
    COUNT(*) FILTER (WHERE f.is_temperature_eligible) AS eligible,
    ROUND(AVG(f.absolute_error) FILTER (WHERE f.is_temperature_eligible), 2) AS mae
FROM public_gold.fact_forecast_accuracy AS f
JOIN public_gold.dim_date AS d ON f.date_key = d.date_key
JOIN public_gold.dim_period AS p ON f.period_key = p.period_key
JOIN public_gold.dim_forecast_location AS l ON f.location_key = l.location_key
WHERE (%(start)s::date IS NULL OR d.full_date >= %(start)s::date)
  AND (%(end)s::date IS NULL OR d.full_date <= %(end)s::date)
  AND (%(locations)s::text[] IS NULL OR l.location_name = ANY(%(locations)s::text[]))
  AND (%(periods)s::text[] IS NULL OR p.period_name = ANY(%(periods)s::text[]))
GROUP BY GROUPING SETS ((), (p.period_name), (l.location_name))
ORDER BY scope, label;
