"""Shared dashboard logic. The app and its verification script use these functions."""
from collections import defaultdict
from contextlib import contextmanager
from decimal import Decimal, ROUND_HALF_UP
import os
from pathlib import Path

QUERY_DIR = Path(__file__).resolve().parent / "queries"


@contextmanager
def gold_connection():
    """Read one consistent warehouse version; share the existing refresh lock."""
    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect(
        host=os.getenv("DB_HOST", "postgres"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "airflow"),
        user=os.getenv("DB_USER", "airflow"),
        password=os.getenv("DB_PASSWORD", "airflow"),
        connect_timeout=10,
        row_factory=dict_row,
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("SET LOCAL statement_timeout = '30s'")
            # Matches the exclusive lock in src/refresh_warehouse.py.
            cur.execute("SELECT pg_advisory_xact_lock_shared(20261121, 12)")
            yield cur


def read_gold(cursor):
    cursor.execute((QUERY_DIR / "comparisons.sql").read_text(encoding="utf-8"))
    rows = cursor.fetchall()
    if len({r["accuracy_key"] for r in rows}) != len(rows):
        raise ValueError("The Gold joins returned duplicate fact keys.")
    if any(r["is_temperature_eligible"] and r["absolute_error"] is None for r in rows):
        raise ValueError("An eligible comparison has no absolute error.")
    if any(r["is_temperature_eligible"] and (
        r["forecast_temperature"] is None or r["observed_temperature"] is None
    ) for r in rows):
        raise ValueError("An eligible comparison is missing a forecast or observation.")
    return rows


def select_rows(rows, start=None, end=None, locations=None, periods=None):
    """Filter the original fact grain; None is unrestricted; [] selects nothing."""
    return [
        r for r in rows
        if (start is None or r["forecast_date"] >= start)
        and (end is None or r["forecast_date"] <= end)
        and (locations is None or r["location_name"] in locations)
        and (periods is None or r["period_name"] in periods)
    ]


def mae_components(rows):
    """Return the unrounded numerator and eligible denominator used by MAE."""
    errors = [Decimal(str(r["absolute_error"])) for r in rows if r["is_temperature_eligible"]]
    return sum(errors, Decimal(0)), len(errors)


def metrics(rows):
    """Return rounded MAE (like PostgreSQL numeric ROUND) and denominators."""
    total_error, n = mae_components(rows)
    mae = (
        (total_error / n).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if n else None
    )
    return {"total": len(rows), "eligible": n, "mae": mae}


def summarize(rows, column):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row[column]].append(row)
    result = []
    for label, group in grouped.items():
        record = {"label": label, **metrics(group)}
        if column == "location_name":
            record["stations"] = ", ".join(sorted({
                r["station_name"] for r in group
                if r["is_temperature_eligible"] and r["station_name"]
            })) or "—"
        result.append(record)
    return result


def chart_data(rows):
    """Single source for chart + verification calculations."""
    return {
        "overall": [{"label": "All", **metrics(rows)}],
        "period": summarize(rows, "period_name"),
        "location": summarize(rows, "location_name"),
    }


def timeline_comparisons(rows):
    """Latest eligible snapshot for each forecast location/date/period.

    The timeline needs one forecast/observation pair per period to draw a line.
    This representative view does not change the all-snapshots MAE calculation.
    """
    latest = {}
    for row in rows:
        if not row["is_temperature_eligible"]:
            continue
        key = (row["location_name"], row["forecast_date"], row["period_name"])
        if key not in latest or (row["retrieved_at"], row["accuracy_key"]) > (
            latest[key]["retrieved_at"], latest[key]["accuracy_key"]
        ):
            latest[key] = row
    return [latest[key] for key in sorted(latest)]


def timeline_series(rows):
    """Long-form points with separate line segments across missing dates."""
    selected = timeline_comparisons(rows)
    series = []
    previous_dates = {}
    segments = defaultdict(int)
    for row in selected:
        key = (row["location_name"], row["period_name"])
        day = row["forecast_date"]
        previous = previous_dates.get(key)
        if previous is not None and (day - previous).days > 1:
            segments[key] += 1
        previous_dates[key] = day
        for label, field in (
            ("Forecasted", "forecast_temperature"),
            ("Observed", "observed_temperature"),
        ):
            series.append({
                "Date": day,
                "Location": row["location_name"],
                "Period": row["period_name"],
                "Series": label,
                "Temperature": float(row[field]),
                "Forecasted temperature": float(row["forecast_temperature"]),
                "Observed temperature": float(row["observed_temperature"]),
                "Absolute error": float(row["absolute_error"]),
                "Station": row["station_name"],
                "Retrieved at": row["retrieved_at"],
                "Segment": segments[key],
            })
    return series
