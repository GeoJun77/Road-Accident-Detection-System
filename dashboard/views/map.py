"""Hotspot map: where collisions concentrate, filtered by period, road user and light, with a detail card."""
import altair as alt
import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st

from lib.db import query
from lib.labels import (DAY_OF_WEEK, DAY_ORDER, LIGHT_FILTER, RISK_COLOR, RISK_LEVELS, ROAD_USER_FILTER,
                        SEVERITY_TREND_NOTE, TRAFFIC_NOTE)

st.title("Road accident hotspots in Great Britain")
st.caption("10,703 hotspots found by HDBSCAN in each local authority district: places of about 300 m "
           "with at least 20 collisions over 2015-2025, ranked by a severity-weighted score.")

# ------------------------------------------------------------------ filters
with st.sidebar:
    st.header("Filters")
    years = st.slider("Years", 2015, 2025, (2015, 2025))
    levels = st.multiselect("Risk level", RISK_LEVELS, default=["Critical"],
                            help="Critical = top 5% of hotspots by severity-weighted score (539 places).")
    road_user = st.selectbox("Road user", list(ROAD_USER_FILTER))
    light = st.selectbox("Light", list(LIGHT_FILTER))
    colour_by = st.radio("Colour hotspots by", ["Risk level (past)", "Forecast 2026-2028"],
                         help="The forecast exists for 7,746 hotspots that were still active in 2021-2025.")
    heat = st.toggle("Show all collisions as a heatmap", value=False)

if not levels:
    st.info("Pick at least one risk level in the sidebar.")
    st.stop()

where = f"c.accident_year BETWEEN :y0 AND :y1 AND {ROAD_USER_FILTER[road_user]} AND {LIGHT_FILTER[light]}"
params = dict(y0=years[0], y1=years[1], levels=list(levels))

hot = query(f"""
    SELECT h.cluster_id, h.district, h.risk_level, h.risk_score, h.n_accidents, h.diameter_m,
           h.forecast_rank, h.forecast_score_per_year,
           ST_X(h.geom::geometry) AS lon, ST_Y(h.geom::geometry) AS lat,
           count(*) AS n_period,
           count(*) FILTER (WHERE c.accident_severity = 1) AS fatal,
           count(*) FILTER (WHERE c.accident_severity = 2) AS serious
    FROM hotspot h JOIN collision c USING (cluster_id)
    WHERE h.risk_level = ANY(:levels) AND {where}
    GROUP BY h.cluster_id""", **params)

# ------------------------------------------------------------------ headline numbers
n_years = years[1] - years[0] + 1
c1, c2, c3, c4 = st.columns(4)
c1.metric("Hotspots shown", f"{len(hot):,}")
c2.metric(f"Collisions in them ({years[0]}-{years[1]})", f"{int(hot.n_period.sum()):,}")
c3.metric("Fatal", f"{int(hot.fatal.sum()):,}")
c4.metric("Serious", f"{int(hot.serious.sum()):,}")

if hot.empty:
    st.warning("No hotspot matches these filters.")
    st.stop()

# ------------------------------------------------------------------ map
hot["radius"] = 60 + 25 * np.sqrt(hot.n_period)               # area grows with the number of collisions
if colour_by.startswith("Risk"):
    hot["color"] = hot.risk_level.map(RISK_COLOR)
else:
    pct = hot.forecast_rank.rank(pct=True)                    # 0 = highest forecast among those shown
    ramp = [[127, 29, 29], [225, 87, 89], [242, 142, 43], [237, 201, 72]]
    hot["color"] = [ramp[min(int(p * 4), 3)] if p == p else [160, 160, 160] for p in pct]
hot["color"] = hot.color.apply(lambda c: c + [200])
hot["forecast_txt"] = hot.forecast_score_per_year.map(lambda v: "no forecast" if v != v else f"{v:.1f} / year")

layers = []
if heat:
    cells = query(f"""
        SELECT round(ST_X(c.geom::geometry)::numeric, 2)::float AS lon,
               round(ST_Y(c.geom::geometry)::numeric, 2)::float AS lat, count(*) AS n
        FROM collision c WHERE {where} GROUP BY 1, 2""", y0=years[0], y1=years[1])
    layers.append(pdk.Layer("HeatmapLayer", cells, get_position=["lon", "lat"], get_weight="n",
                            radius_pixels=25, opacity=0.5))
layers.append(pdk.Layer("ScatterplotLayer", hot, id="hotspots", get_position=["lon", "lat"],
                        get_radius="radius", get_fill_color="color", pickable=True,
                        radius_min_pixels=3, radius_max_pixels=30,   # visible at country scale
                        stroked=True, get_line_color=[255, 255, 255], line_width_min_pixels=1))
if hot.lat.max() - hot.lat.min() > 1.5:          # spread over the country: show Great Britain
    view = pdk.ViewState(latitude=54.2, longitude=-2.8, zoom=4.9, pitch=0)
else:
    view = pdk.ViewState(latitude=float(hot.lat.mean()), longitude=float(hot.lon.mean()), zoom=10, pitch=0)
tooltip = {"html": "<b>Hotspot {cluster_id}</b> · {risk_level}<br/>{n_period} collisions in the period "
                   "({fatal} fatal, {serious} serious)<br/>Forecast 2026-2028: {forecast_txt}",
           "style": {"fontSize": "13px"}}
event = st.pydeck_chart(pdk.Deck(layers=layers, initial_view_state=view, tooltip=tooltip, map_style="light"),
                        on_select="rerun", selection_mode="single-object", key="hotspot_map", height=560)
st.caption(f"Circle area = collisions in {years[0]}-{years[1]}. Click a hotspot for its details. {TRAFFIC_NOTE}")

# ------------------------------------------------------------------ detail card
picked = (event.selection.objects.get("hotspots") or []) if event and event.selection else []
if not picked:
    st.info("Click a hotspot on the map to see why it is dangerous.")
    top = hot.sort_values(["n_period", "fatal"], ascending=False).head(15)
    st.subheader("Most collisions in the selected period")
    st.dataframe(top[["cluster_id", "district", "risk_level", "n_period", "fatal", "serious", "forecast_rank"]]
                 .rename(columns={"cluster_id": "Hotspot", "district": "District", "risk_level": "Risk level",
                                  "n_period": "Collisions", "fatal": "Fatal", "serious": "Serious",
                                  "forecast_rank": "Forecast rank"}),
                 hide_index=True, use_container_width=True,
                 column_config={"Hotspot": st.column_config.NumberColumn(format="%d")})
    st.stop()

hid = int(picked[0]["cluster_id"])
h = query("""SELECT h.*, ST_X(h.geom::geometry) AS lon, ST_Y(h.geom::geometry) AS lat,
                    (SELECT count(*) FROM hotspot) AS n_hotspots
             FROM hotspot h WHERE cluster_id = :id""", id=hid).iloc[0]
st.divider()
st.subheader(f"Hotspot {hid} · {h.risk_level} · district {h.district}")

a, b, c, d = st.columns(4)
a.metric("Collisions 2015-2025", f"{h.n_accidents}")
b.metric("Fatal / serious", f"{h.n_fatal} / {h.n_serious}")
c.metric("Risk score", f"{h.risk_score:.1f} / 100", help="Percentile of the severity-weighted score.")
d.metric("Forecast 2026-2028", "none" if pd.isna(h.forecast_rank) else f"rank {int(h.forecast_rank):,}",
         help="Severity-weighted collisions per year expected in 2026-2028, ranked among 12,760 "
              "hotspots active in 2021-2025 (1 = highest).")

per_year = query("""SELECT accident_year AS year,
                           count(*) FILTER (WHERE accident_severity = 3) AS "Slight",
                           count(*) FILTER (WHERE accident_severity = 2) AS "Serious",
                           count(*) FILTER (WHERE accident_severity = 1) AS "Fatal"
                    FROM collision WHERE cluster_id = :id GROUP BY 1 ORDER BY 1""", id=hid)
per_year = per_year.set_index("year").reindex(range(2015, 2026), fill_value=0).reset_index()
long = per_year.melt("year", var_name="Severity", value_name="Collisions")
left, right = st.columns(2)
with left:
    st.markdown("**Collisions per year**")
    st.altair_chart(alt.Chart(long).mark_bar().encode(
        x=alt.X("year:O", title=None), y=alt.Y("Collisions:Q", title=None),
        color=alt.Color("Severity:N", scale=alt.Scale(domain=["Fatal", "Serious", "Slight"],
                                                      range=["#7f1d1d", "#e15759", "#f28e2b"])),
        order=alt.Order("Severity:N", sort="descending"), tooltip=["year", "Severity", "Collisions"]),
        use_container_width=True)
    st.caption(SEVERITY_TREND_NOTE)

when = query("""SELECT day_of_week, hour, count(*) AS n FROM collision
                WHERE cluster_id = :id AND hour IS NOT NULL GROUP BY 1, 2""", id=hid)
when["day"] = when.day_of_week.map(DAY_OF_WEEK)
with right:
    st.markdown("**When collisions happen**")
    st.altair_chart(alt.Chart(when).mark_rect().encode(
        x=alt.X("hour:O", title="Hour"), y=alt.Y("day:O", sort=DAY_ORDER, title=None),
        color=alt.Color("n:Q", title="Collisions", scale=alt.Scale(scheme="orangered")),
        tooltip=["day", "hour", "n"]), use_container_width=True)

prof = query("""
    SELECT avg((light_conditions IN (4,5,6,7))::int) AS dark, avg((road_surface_conditions = 2)::int) AS wet,
           avg(pedestrian_involved) AS pedestrian, avg(has_bicycle) AS bicycle, avg(has_motorcycle) AS motorcycle,
           avg(has_hgv) AS hgv, avg((junction_detail <> 0)::int) AS junction,
           mode() WITHIN GROUP (ORDER BY speed_limit) AS speed
    FROM collision WHERE cluster_id = :id""", id=hid).iloc[0]
nat = query("""
    SELECT avg((light_conditions IN (4,5,6,7))::int) AS dark, avg((road_surface_conditions = 2)::int) AS wet,
           avg(pedestrian_involved) AS pedestrian, avg(has_bicycle) AS bicycle, avg(has_motorcycle) AS motorcycle,
           avg(has_hgv) AS hgv, avg((junction_detail <> 0)::int) AS junction
    FROM collision""").iloc[0]
st.markdown(f"**Profile of its collisions** (usual speed limit: {int(prof.speed) if pd.notna(prof.speed) else '?'} mph)")
names = {"dark": "In darkness", "wet": "Wet road", "pedestrian": "Pedestrian involved", "bicycle": "Bicycle involved",
         "motorcycle": "Motorcycle involved", "hgv": "HGV involved", "junction": "At a junction"}
profile = pd.DataFrame({"Factor": list(names.values()),
                        "This hotspot": [100 * float(prof[k] or 0) for k in names],
                        "All of GB": [100 * float(nat[k] or 0) for k in names]})
st.altair_chart(alt.Chart(profile.melt("Factor", var_name="Where", value_name="Share (%)")).mark_bar().encode(
    y=alt.Y("Factor:N", title=None, sort=list(names.values())), x=alt.X("Share (%):Q"),
    yOffset=alt.YOffset("Where:N", sort=["This hotspot", "All of GB"]),
    color=alt.Color("Where:N", sort=["This hotspot", "All of GB"],
                    scale=alt.Scale(domain=["This hotspot", "All of GB"], range=["#e15759", "#9ecae9"])),
    tooltip=["Factor", "Where", alt.Tooltip("Share (%):Q", format=".1f")]), use_container_width=True)

if st.button(f"Search all collisions within 500 m of hotspot {hid}", type="primary"):
    st.session_state["search_target"] = (float(h.lat), float(h.lon))
    st.switch_page("views/search.py")
