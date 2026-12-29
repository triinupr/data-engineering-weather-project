"""Reconcile the exact app calculations with independent PostgreSQL aggregates."""
import argparse
from decimal import Decimal

from dashboard_data import QUERY_DIR, chart_data, gold_connection, read_gold, select_rows, timeline_comparisons


def comparable(data):
    return {
        (scope, row["label"]): (row["total"], row["eligible"], row["mae"])
        for scope, rows in data.items() for row in rows
    }


def check(cursor, rows, name, **filters):
    params = dict(start=None, end=None, locations=None, periods=None)
    params.update(filters)
    actual = comparable(chart_data(select_rows(rows, **params)))
    cursor.execute((QUERY_DIR / "reconcile.sql").read_text(encoding="utf-8"), params)
    expected = {
        (r["scope"], r["label"]): (r["total"], r["eligible"], r["mae"])
        for r in cursor.fetchall()
    }
    if actual != expected:
        raise AssertionError(f"{name}: dashboard {actual!r} != SQL {expected!r}")
    print(f"PASS: {name} - app and SQL totals, eligible counts and MAE are identical")
    for (scope, label), (total, eligible, mae) in sorted(actual.items()):
        print(f"  {scope:8} {label:14} rows={total:3} eligible={eligible:3} MAE={mae}")
    return actual


def check_timeline(cursor, rows, name, **filters):
    params = dict(start=None, end=None, locations=None, periods=None)
    params.update(filters)

    def comparable_timeline(comparisons):
        return {
            (r["location_name"], r["forecast_date"], r["period_name"]): (
                r["accuracy_key"], r["retrieved_at"], r["forecast_temperature"],
                r["observed_temperature"], r["absolute_error"],
            )
            for r in comparisons
        }

    actual = comparable_timeline(timeline_comparisons(select_rows(rows, **params)))
    cursor.execute((QUERY_DIR / "timeline.sql").read_text(encoding="utf-8"), params)
    expected = comparable_timeline(cursor.fetchall())
    if actual != expected:
        raise AssertionError(f"{name}: dashboard timeline does not match the latest eligible SQL snapshots")
    print(f"PASS: {name} - {len(actual)} latest eligible forecast/observation pairs match SQL")


def assert_reference(baseline, day, parnu):
    # The existing Project 2 frozen dataset is the independent expected reference.
    # See sql/analytical_queries.sql and results/analytical_queries.txt (Q0-Q3).
    expected = {
        ("overall", "All"): (384, Decimal("1.08")),
        ("period", "Day"): (192, Decimal("0.82")),
        ("period", "Night"): (192, Decimal("1.35")),
        ("location", "Harku"): (64, Decimal("1.00")),
        ("location", "Jõhvi"): (64, Decimal("1.19")),
        ("location", "Kuressaare"): (64, Decimal("1.16")),
        ("location", "Pärnu"): (64, Decimal("0.93")),
        ("location", "Tartu"): (64, Decimal("1.05")),
        ("location", "Türi"): (64, Decimal("1.17")),
    }
    if baseline[("overall", "All")][0] != 528:
        raise AssertionError("Expected 528 total frozen fact rows")
    observed = {key: value[1:] for key, value in baseline.items()}
    if observed != expected:
        raise AssertionError(f"Frozen reference mismatch: {observed!r}")
    if day[("overall", "All")][1:] != expected[("period", "Day")]:
        raise AssertionError("Day filter disagrees with Project 2 Q2")
    if parnu[("overall", "All")][1:] != expected[("location", "Pärnu")]:
        raise AssertionError("Pärnu filter disagrees with Project 2 Q3")
    print("PASS: frozen Project 2 baseline and Day/Pärnu filters match saved reference values")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frozen", action="store_true", help="Also assert Project 2 frozen reference values.")
    args = parser.parse_args()
    with gold_connection() as cursor:
        rows = read_gold(cursor)
        if not rows:
            raise AssertionError("Gold fact table is empty")
        cursor.execute("SELECT COUNT(*) AS n FROM public_gold.fact_forecast_accuracy")
        n = cursor.fetchone()["n"]
        if len(rows) != n:
            raise AssertionError(f"Fact join returned {len(rows)} rows; Gold has {n}")
        print(f"PASS: dashboard joins preserve all {n} Gold fact rows")
        print(f"Forecast dates: {min(r['forecast_date'] for r in rows)} to "
              f"{max(r['forecast_date'] for r in rows)}")
        print(f"Latest forecast retrieved_at: {max(r['retrieved_at'] for r in rows)}")
        baseline = check(cursor, rows, "All dates / locations / periods")
        day = check(cursor, rows, "Day only", periods=["Day"])
        parnu = check(cursor, rows, "Pärnu only", locations=["Pärnu"])
        first = min(r["forecast_date"] for r in rows)
        check(cursor, rows, "First forecast date", start=first, end=first)
        check(cursor, rows, "Day + Pärnu + first date", start=first, end=first,
              locations=["Pärnu"], periods=["Day"])
        check(cursor, rows, "Empty location selection", locations=[])
        check_timeline(cursor, rows, "Timeline, all locations / dates / periods")
        check_timeline(cursor, rows, "Timeline, Pärnu only", locations=["Pärnu"])
        check_timeline(cursor, rows, "Timeline, Pärnu Day", locations=["Pärnu"], periods=["Day"])
        check_timeline(cursor, rows, "Timeline, first forecast date", start=first, end=first)
        check_timeline(cursor, rows, "Timeline, empty location selection", locations=[])
        if args.frozen:
            assert_reference(baseline, day, parnu)


if __name__ == "__main__":
    main()
