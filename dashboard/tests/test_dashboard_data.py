"""Fast tests for filtering and metric correctness, independent of Docker."""
from datetime import date, datetime, timezone
from decimal import Decimal
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dashboard_data import chart_data, mae_components, metrics, select_rows, timeline_comparisons, timeline_series
from verify_dashboard import comparable


def row(day, location, period, eligible, error):
    return dict(
        forecast_date=date(2026, 10, day),
        location_name=location,
        period_name=period,
        station_name=location,
        is_temperature_eligible=eligible,
        absolute_error=Decimal(error) if error is not None else None,
    )


class DashboardDataTests(unittest.TestCase):
    def setUp(self):
        # Deliberately unequal groups and missing observations: averaging subgroup
        # means or treating missing errors as zeros would give a wrong KPI.
        self.rows = [
            row(4, "Pärnu", "Day", True, "0.5"),
            row(4, "Pärnu", "Night", True, "2"),
            row(4, "Tartu", "Day", True, "1"),
            row(5, "Tartu", "Day", True, "0"),
            row(5, "Tartu", "Night", False, None),
        ]

    def test_mae_is_weighted_by_actual_comparisons(self):
        self.assertEqual(metrics(self.rows), dict(total=5, eligible=4, mae=Decimal("0.88")))

    def test_filters_apply_to_both_charts_and_headline(self):
        data = comparable(chart_data(select_rows(self.rows, locations=["Pärnu"])))
        self.assertEqual(data[("overall", "All")], (2, 2, Decimal("1.25")))
        self.assertEqual(data[("period", "Day")], (1, 1, Decimal("0.50")))
        self.assertEqual(data[("period", "Night")], (1, 1, Decimal("2.00")))
        self.assertEqual(data[("location", "Pärnu")], (2, 2, Decimal("1.25")))
        self.assertNotIn(("location", "Tartu"), data)

    def test_day_filter_and_date_filter_intersect(self):
        data = comparable(chart_data(select_rows(
            self.rows, start=date(2026, 10, 4), end=date(2026, 10, 4), periods=["Day"]
        )))
        self.assertEqual(data[("overall", "All")], (2, 2, Decimal("0.75")))
        self.assertNotIn(("period", "Night"), data)

    def test_missing_measurements_are_not_zero_errors(self):
        selected = select_rows(self.rows, start=date(2026, 10, 5), periods=["Night"])
        self.assertEqual(metrics(selected), dict(total=1, eligible=0, mae=None))

    def test_zero_temperature_error_remains_eligible(self):
        selected = select_rows(self.rows, start=date(2026, 10, 5), periods=["Day"])
        self.assertEqual(metrics(selected), dict(total=1, eligible=1, mae=Decimal("0.00")))

    def test_empty_filter_selects_nothing(self):
        self.assertEqual(select_rows(self.rows, locations=[]), [])
        self.assertEqual(metrics([]), dict(total=0, eligible=0, mae=None))

    def test_rounding_matches_postgresql_numeric(self):
        self.assertEqual(metrics([row(4, "Pärnu", "Day", True, "1.005")])["mae"], Decimal("1.01"))

    def test_mae_components_reconcile_numerator_and_denominator(self):
        self.assertEqual(mae_components(self.rows), (Decimal("3.5"), 4))
        self.assertEqual(mae_components([]), (Decimal("0"), 0))

    def test_timeline_latest_eligible_and_separate_periods(self):
        def point(key, day, period, hour, eligible, forecast, observed, location="Pärnu"):
            return dict(
                accuracy_key=key,
                forecast_date=date(2026, 10, day),
                period_name=period,
                location_name=location,
                station_name=location,
                retrieved_at=datetime(2026, 10, day-1, hour, tzinfo=timezone.utc),
                is_temperature_eligible=eligible,
                forecast_temperature=Decimal(forecast),
                observed_temperature=Decimal(observed),
                absolute_error=abs(Decimal(forecast)-Decimal(observed)) if eligible else None,
            )
        comparisons = [
            point(1, 4, "Day", 9, True, "10", "9"),
            point(2, 4, "Day", 10, True, "12", "9"),
            point(3, 4, "Day", 11, False, "99", "9"),
            point(4, 4, "Night", 10, True, "3", "4"),
            point(5, 6, "Day", 10, True, "11", "11"),
            point(6, 4, "Day", 10, True, "13", "9", location="Tartu"),
        ]
        selected = select_rows(comparisons, locations=["Pärnu"])
        pairs = timeline_comparisons(selected)
        self.assertEqual([r["accuracy_key"] for r in pairs], [2, 4, 5])
        points = timeline_series(selected)
        self.assertEqual(len(points), 6)
        self.assertEqual(
            [(p["Series"], p["Temperature"], p["Segment"]) for p in points if p["Period"] == "Day"],
            [("Forecasted", 12.0, 0), ("Observed", 9.0, 0),
             ("Forecasted", 11.0, 1), ("Observed", 11.0, 1)],
        )
        self.assertEqual(len(timeline_comparisons(comparisons)), 4)
        # MAE still includes both eligible Day forecasts for 4 October.
        self.assertEqual(metrics(selected)["eligible"], 4)
        self.assertEqual(timeline_series(select_rows(comparisons, periods=[])), [])


if __name__ == "__main__":
    unittest.main()
