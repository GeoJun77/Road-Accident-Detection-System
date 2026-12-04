"""Statistics: when, where and to whom collisions happen, for Great Britain or one district."""
import altair as alt
import pandas as pd
import streamlit as st

from lib.db import query
from lib.labels import DAY_OF_WEEK, DAY_ORDER, LIGHT, ROAD_TYPE, SEVERITY_TREND_NOTE, SURFACE, WEATHER, district_name, label

st.title("Statistics")

districts = query("SELECT district, count(*) AS n FROM collision GROUP BY 1 ORDER BY 1")
with st.sidebar:
    st.header("Scope")
    years = st.slider("Years", 2015, 2025, (2015, 2025), key="stats_years")
    codes = sorted(districts.district.dropna(), key=district_name)
    district = st.selectbox("District", ["All of Great Britain"] + codes,
                            format_func=lambda c: c if c.startswith("All") else district_name(c),
                            help="Local authority district.")

scope = "c.accident_year BETWEEN :y0 AND :y1" + ("" if district.startswith("All") else " AND c.district = :d")
P = dict(y0=years[0], y1=years[1], d=district)
where_label = "Great Britain" if district.startswith("All") else district_name(district)

tot = query(f"""SELECT count(*) AS n, count(*) FILTER (WHERE accident_severity = 1) AS fatal,
                       count(*) FILTER (WHERE accident_severity = 2) AS serious,
                       count(DISTINCT cluster_id) FILTER (WHERE cluster_id >= 0) AS hotspots
                FROM collision c WHERE {scope}""", **P).iloc[0]
k = st.columns(4)
k[0].metric(f"Collisions, {where_label}", f"{int(tot.n):,}")
k[1].metric("Fatal", f"{int(tot.fatal):,}")
k[2].metric("Serious", f"{int(tot.serious):,}")
k[3].metric("Hotspots with collisions", f"{int(tot.hotspots):,}")

# ------------------------------------------------------------------ trend
st.subheader("Collisions per year")
yr = query(f"""SELECT accident_year AS year, count(*) AS collisions,
                      100.0 * avg((accident_severity <= 2)::int) AS ksi
               FROM collision c WHERE {scope} GROUP BY 1 ORDER BY 1""", **P)
base = alt.Chart(yr).encode(x=alt.X("year:O", title=None))
st.altair_chart(alt.layer(
    base.mark_bar(color="#9ecae9").encode(y=alt.Y("collisions:Q", title="Collisions"),
                                          tooltip=["year", "collisions"]),
    base.mark_line(color="#b91c1c", point=True).encode(
        y=alt.Y("ksi:Q", title="% serious or fatal", scale=alt.Scale(zero=False)),
        tooltip=["year", alt.Tooltip("ksi:Q", format=".1f", title="% serious or fatal")]),
).resolve_scale(y="independent"), use_container_width=True)
st.caption("Bars: collisions. Line: share that are serious or fatal. 2020-2021: COVID lockdowns. "
           + SEVERITY_TREND_NOTE)

# ------------------------------------------------------------------ when
st.subheader("When collisions happen")
hw = query(f"""SELECT day_of_week, hour, count(*) AS n, 100.0 * avg((accident_severity <= 2)::int) AS ksi
               FROM collision c WHERE {scope} AND hour IS NOT NULL GROUP BY 1, 2""", **P)
hw["day"] = hw.day_of_week.map(DAY_OF_WEEK)
measure = st.radio("Colour by", ["Number of collisions", "% serious or fatal"], horizontal=True)
field, title, scheme = (("n", "Collisions", "orangered") if measure.startswith("Number")
                        else ("ksi", "% serious or fatal", "reds"))
st.altair_chart(alt.Chart(hw).mark_rect().encode(
    x=alt.X("hour:O", title="Hour of day"), y=alt.Y("day:O", sort=DAY_ORDER, title=None),
    color=alt.Color(f"{field}:Q", title=title, scale=alt.Scale(scheme=scheme)),
    tooltip=["day", "hour", "n", alt.Tooltip("ksi:Q", format=".1f", title="% serious or fatal")]),
    use_container_width=True)
st.caption("Most collisions happen in the rush hours; the most severe ones happen at night, when roads are "
           "emptier and faster.")

# ------------------------------------------------------------------ who and conditions
left, right = st.columns(2, gap="large")
with left:
    st.subheader("Road users")
    users = query(f"""
        SELECT u.name, count(*) AS n, 100.0 * avg((accident_severity <= 2)::int) AS ksi,
               100.0 * avg((accident_severity = 1)::int) AS fatal
        FROM collision c, LATERAL (VALUES ('Pedestrian', c.pedestrian_involved), ('Bicycle', c.has_bicycle),
                                         ('Motorcycle', c.has_motorcycle), ('HGV', c.has_hgv),
                                         ('Bus or coach', c.has_bus), ('All collisions', 1)) AS u(name, flag)
        WHERE {scope} AND u.flag = 1 GROUP BY 1""", **P)
    users = users.sort_values("ksi", ascending=False)
    st.altair_chart(alt.Chart(users).mark_bar().encode(
        x=alt.X("ksi:Q", title="% serious or fatal"), y=alt.Y("name:N", sort="-x", title=None),
        color=alt.condition(alt.datum.name == "All collisions", alt.value("#9ecae9"), alt.value("#e15759")),
        tooltip=["name", alt.Tooltip("n:Q", format=",", title="collisions"),
                 alt.Tooltip("ksi:Q", format=".1f", title="% serious or fatal"),
                 alt.Tooltip("fatal:Q", format=".2f", title="% fatal")]), use_container_width=True)
    st.caption("Share of collisions involving each road user that are serious or fatal.")

with right:
    st.subheader("Speed limit")
    sp = query(f"""SELECT speed_limit, count(*) AS n, 100.0 * avg((accident_severity <= 2)::int) AS ksi,
                          100.0 * avg((accident_severity = 1)::int) AS fatal
                   FROM collision c WHERE {scope} AND speed_limit IN (20, 30, 40, 50, 60, 70) GROUP BY 1""", **P)
    st.altair_chart(alt.Chart(sp).mark_bar(color="#e15759").encode(
        x=alt.X("speed_limit:O", title="Speed limit (mph)"), y=alt.Y("fatal:Q", title="% fatal"),
        tooltip=["speed_limit", alt.Tooltip("n:Q", format=","), alt.Tooltip("fatal:Q", format=".2f"),
                 alt.Tooltip("ksi:Q", format=".1f", title="% serious or fatal")]), use_container_width=True)
    st.caption("Fatal share by speed limit: the strongest driver of severity in the model too.")

st.subheader("Conditions")
cond_cols = {"Light": ("light_conditions", LIGHT), "Weather": ("weather_conditions", WEATHER),
             "Road surface": ("road_surface_conditions", SURFACE), "Road type": ("road_type", ROAD_TYPE)}
choice = st.radio("Condition", list(cond_cols), horizontal=True)
col, mapping = cond_cols[choice]
cd = query(f"""SELECT {col} AS code, count(*) AS n, 100.0 * avg((accident_severity <= 2)::int) AS ksi
               FROM collision c WHERE {scope} AND {col} IS NOT NULL GROUP BY 1 HAVING count(*) >= 50""", **P)
cd["condition"] = cd.code.map(lambda v: label(mapping, v))
st.altair_chart(alt.Chart(cd).mark_bar(color="#f28e2b").encode(
    x=alt.X("ksi:Q", title="% serious or fatal"), y=alt.Y("condition:N", sort="-x", title=None),
    tooltip=["condition", alt.Tooltip("n:Q", format=","), alt.Tooltip("ksi:Q", format=".1f")]),
    use_container_width=True)
st.caption("Groups with fewer than 50 collisions are hidden.")

# ------------------------------------------------------------------ districts
if district.startswith("All"):
    st.subheader("Districts")
    dist = query("""
        SELECT c.district, count(*) AS collisions, count(*) FILTER (WHERE accident_severity = 1) AS fatal,
               round(100.0 * avg((accident_severity <= 2)::int), 1) AS ksi_pct,
               (SELECT count(*) FROM hotspot h WHERE h.district = c.district AND h.risk_level = 'Critical') AS critical
        FROM collision c WHERE c.accident_year BETWEEN :y0 AND :y1 GROUP BY 1""", y0=years[0], y1=years[1])
    sort = st.radio("Rank districts by", ["Collisions", "Fatal", "Critical hotspots"], horizontal=True)
    key = {"Collisions": "collisions", "Fatal": "fatal", "Critical hotspots": "critical"}[sort]
    dist = dist.sort_values(key, ascending=False).head(20)
    dist["district"] = dist.district.map(district_name)
    dist.columns = ["District", "Collisions", "Fatal", "% serious or fatal", "Critical hotspots"]
    st.dataframe(dist, hide_index=True, use_container_width=True)
    st.caption("Raw counts favour large and busy districts: there is no population or traffic data to "
               "normalise by.")
