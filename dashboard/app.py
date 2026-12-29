"""Project 3: temperature forecast accuracy dashboard over the existing Gold layer."""
import logging
from datetime import timedelta, timezone

import altair as alt
import pandas as pd
import streamlit as st

from dashboard_data import chart_data, gold_connection, mae_components, read_gold, select_rows, timeline_series

st.set_page_config(page_title="Estonian weather forecast accuracy", page_icon="🌦️", layout="wide")
st.title("How accurate are Estonia’s temperature forecasts?")
st.write("Compare temperature forecast error across forecast locations and daytime versus nighttime periods.")

@st.cache_data(ttl=60, show_spinner="Reading the weather warehouse…")
def load_data():
    with gold_connection() as cursor:
        return read_gold(cursor)

st.sidebar.header("Filters")
if st.sidebar.button("Refresh warehouse data", use_container_width=True):
    load_data.clear()

try:
    records = load_data()
except Exception:
    logging.exception("Could not read the Gold warehouse")
    st.error("Unable to read the Gold warehouse. Check that PostgreSQL is running and "
             "the Project 2 dbt build has completed. If a scheduled refresh is underway, try again shortly.")
    st.stop()

if not records:
    st.info("The Gold fact table contains no forecast comparisons. Run the warehouse rebuild first.")
    st.stop()

dates = [r["forecast_date"] for r in records]
first_date, last_date = min(dates), max(dates)
locations = sorted({r["location_name"] for r in records})
periods = [p for p in ("Day", "Night") if any(r["period_name"] == p for r in records)]

date_range = st.sidebar.date_input(
    "Forecast date", value=(first_date, last_date), min_value=first_date, max_value=last_date,
)
selected_locations = st.sidebar.multiselect("Forecast locations", locations, default=locations)
selected_periods = st.sidebar.multiselect("Periods", periods, default=periods)
st.sidebar.caption("Each filter applies to the headline values and all charts.")
if not isinstance(date_range, (tuple, list)) or len(date_range) != 2:
    st.info("Select a start and end date to display results.")
    st.stop()

visible = select_rows(
    records, start=date_range[0], end=date_range[1],
    locations=selected_locations, periods=selected_periods,
)
if not visible:
    st.info("No forecast rows match these filters. Expand the selection to see results.")
    st.stop()

data = chart_data(visible)
overall = data["overall"][0]
eligible = overall["eligible"]
coverage = eligible / overall["total"]
latest = max((r["retrieved_at"] for r in records if r["retrieved_at"]), default=None)
latest_label = latest.strftime("%d %b %Y %H:%M %Z") if latest else "not available"
st.caption(
    f"Warehouse forecast dates: {first_date:%d %b %Y} – {last_date:%d %b %Y} | "
    f"Latest forecast retrieval: {latest_label} | All eligible forecast snapshots"
)
left, middle, right = st.columns(3)
left.metric("Mean absolute error", f"{overall['mae']:.2f} °C" if overall["mae"] is not None else "N/A")
middle.metric("Eligible comparisons", f"{eligible:,} / {overall['total']:,}")
right.metric("Temperature coverage", f"{coverage:.1%}")
st.caption("Lower MAE is better. Temperature coverage is the share of selected fact rows eligible for temperature analysis.")

with st.expander("How is mean absolute error (MAE) calculated?", expanded=True):
    st.latex(r"\mathrm{MAE} = \frac{\sum_{i=1}^{N} |T_{\mathrm{forecast},i} - T_{\mathrm{observed},i}|}{N}")
    st.caption("N is the number of eligible forecast–observation comparisons in the current selection. "
               "Day uses maximum temperatures and Night uses minimum temperatures. "
               "Only eligible comparisons enter the numerator and denominator.")
    if eligible:
        total_error, n = mae_components(visible)
        st.write(f"**Current selection:** {total_error:,.2f} °C total absolute error ÷ "
                 f"{n:,} comparisons = **{overall['mae']:.2f} °C MAE**.")
    else:
        st.write("No eligible comparisons: MAE is undefined.")

if eligible == 0:
    st.warning("These filters include forecast rows, but none have a valid temperature comparison. "
               "MAE is undefined, not zero.")
    st.stop()

# Both chart axes use the same zero baseline and scale, to aid comparison.
max_error = max(float(r["mae"]) for scope in ("period", "location")
                for r in data[scope] if r["mae"] is not None)
x_max = max(0.5, max_error * 1.38)

def show_chart(rows, axis_label, sort_order, color):
    frame = pd.DataFrame([{
        "Group": r["label"],
        "MAE": float(r["mae"]),
        "Eligible": r["eligible"],
        "Forecast rows": r["total"],
        "Station": r.get("stations", "—"),
        "Label": f"{r['mae']:.2f} °C  (n={r['eligible']})",
    } for r in rows if r["mae"] is not None])
    if frame.empty:
        st.info("No eligible comparisons.")
        return
    tooltip = [
        alt.Tooltip("Group:N", title=axis_label),
        alt.Tooltip("MAE:Q", title="Temperature MAE (°C)", format=".2f"),
        alt.Tooltip("Eligible:Q", title="Eligible comparisons", format="d"),
        alt.Tooltip("Forecast rows:Q", title="Selected forecast rows", format="d"),
    ]
    if axis_label == "Forecast location":
        tooltip.append(alt.Tooltip("Station:N", title="Observation station"))
    base = alt.Chart(frame).encode(
        y=alt.Y("Group:N", title=None, sort=sort_order, axis=alt.Axis(labelLimit=180)),
        x=alt.X("MAE:Q", title="Mean absolute error (°C)", scale=alt.Scale(domain=[0, x_max])),
        tooltip=tooltip,
    )
    chart = (
        base.mark_bar(color=color, cornerRadiusEnd=4, size=28)
        + base.mark_text(align="left", dx=7, fontSize=11, color="#172A3A").encode(text="Label:N")
    ).properties(height=max(125, 45 * len(frame))).configure_view(stroke=None)
    st.altair_chart(chart, use_container_width=True)
    missing = [r["label"] for r in rows if r["mae"] is None]
    if missing:
        st.caption("No eligible comparisons: " + ", ".join(missing) + ".")

st.divider()
st.subheader("Daytime versus nighttime accuracy")
st.caption("Day compares forecast maximum with observed hourly maximum; Night compares forecast minimum with observed hourly minimum.")
show_chart(data["period"], "Period", ["Day", "Night"], "#1D70A2")

st.subheader("Temperature accuracy by forecast location")
st.caption("Locations ranked by MAE, with the largest error first. The tooltip identifies the mapped observation station.")
show_chart(data["location"], "Forecast location", "-x", "#297F75")

st.divider()
st.subheader("Forecasted versus observed temperatures over time")
st.caption(
    "Compare the forecast with the observation for a single location. Each date and period uses the "
    "latest eligible forecast snapshot. The MAE above still includes all eligible snapshots."
)
timeline_locations = sorted({r["location_name"] for r in visible})
timeline_location = st.selectbox("Location for timeline", timeline_locations)
timeline = timeline_series(select_rows(visible, locations=[timeline_location]))

if not timeline:
    st.info("There are no eligible temperature comparisons for this location in the selected date range and periods.")
else:
    timeline_frame = pd.DataFrame(timeline)
    timeline_frame["Date"] = pd.to_datetime(timeline_frame["Date"])
    timeline_frame["Retrieved at"] = timeline_frame["Retrieved at"].map(
        lambda value: value.astimezone(timezone.utc).strftime("%d %b %Y, %H:%M UTC")
    )
    min_temp = float(timeline_frame["Temperature"].min())
    max_temp = float(timeline_frame["Temperature"].max())
    padding = max(0.5, (max_temp - min_temp) * 0.08)
    y_domain = [min_temp - padding, max_temp + padding]
    start, end = date_range
    if start == end:
        start, end = start - timedelta(days=1), end + timedelta(days=1)
    x_domain = [
        alt.DateTime(year=day.year, month=day.month, date=day.day)
        for day in (start, end)
    ]

    def show_timeline(period):
        frame = timeline_frame[timeline_frame["Period"] == period]
        st.markdown("**" + ("Day — maximum temperature" if period == "Day" else "Night — minimum temperature") + "**")
        if frame.empty:
            st.info("No eligible comparisons for this period.")
            return
        st.caption(f"{frame['Date'].nunique()} dates with eligible comparisons")
        chart = alt.Chart(frame).mark_line(point=True, strokeWidth=2.2).encode(
            x=alt.X("Date:T", title="Forecast date", scale=alt.Scale(domain=x_domain),
                    axis=alt.Axis(format="%d %b", tickCount=5, labelOverlap=True)),
            y=alt.Y("Temperature:Q", title="Temperature (°C)", scale=alt.Scale(domain=y_domain, zero=False)),
            color=alt.Color("Series:N", title=None,
                            scale=alt.Scale(domain=["Forecasted", "Observed"], range=["#1D70A2", "#B06016"]),
                            legend=alt.Legend(orient="top")),
            strokeDash=alt.StrokeDash("Series:N", scale=alt.Scale(
                domain=["Forecasted", "Observed"], range=[[5, 3], [1, 0]]
            ), legend=None),
            detail=alt.Detail("Segment:N"),
            order=alt.Order("Date:T"),
            tooltip=[
                alt.Tooltip("Date:T", title="Forecast date", format="%d %b %Y"),
                alt.Tooltip("Station:N", title="Observation station"),
                alt.Tooltip("Forecasted temperature:Q", title="Forecasted (°C)", format=".1f"),
                alt.Tooltip("Observed temperature:Q", title="Observed (°C)", format=".1f"),
                alt.Tooltip("Absolute error:Q", title="Absolute error (°C)", format=".2f"),
                alt.Tooltip("Retrieved at:N", title="Forecast retrieved"),
            ],
        ).properties(height=290).configure_view(stroke=None)
        st.altair_chart(chart, use_container_width=True)

    if len(selected_periods) == 2:
        day_col, night_col = st.columns(2)
        with day_col:
            show_timeline("Day")
        with night_col:
            show_timeline("Night")
    else:
        show_timeline(selected_periods[0])
    st.caption("Gaps indicate dates without an eligible comparison. Observations are period extrema from hourly samples, not instantaneous readings.")

with st.expander("Exact chart values and comparison counts"):
    for name in ("period", "location"):
        st.write("**" + ("Day/night" if name == "period" else "Locations") + "**")
        display = pd.DataFrame(data[name]).rename(columns={
            "label": "Group", "mae": "MAE (°C)", "eligible": "Eligible", "total": "Forecast rows", "stations": "Observation station",
        })
        display["MAE (°C)"] = display["MAE (°C)"].map(lambda x: f"{x:.2f}" if x is not None else "N/A")
        st.dataframe(display, hide_index=True, use_container_width=True)

st.divider()
st.caption(
    "Method and limitations: Only prospective forecasts for completed periods with mapped stations and complete temperature coverage are eligible. "
    "Day (06:00–18:00) and Night (preceding 18:00–06:00) use assumed local-time boundaries; hourly observations may miss actual extrema. "
    "Multiple eligible snapshots can describe the same forecast period. The analysed autumn sample does not establish year-round accuracy or causal differences between locations. "
    "Differences in sample size and forecast conditions should be considered when interpreting the results."
)
