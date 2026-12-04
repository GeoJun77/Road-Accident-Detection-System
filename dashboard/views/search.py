"""Search: the retrieval component. Pick a point, get the collisions within a radius, ranked.

Ranking (SQL function collisions_near in sql/03_search.sql): most severe first, then closest, then most
recent. The spatial filter uses a GIST index, so a search over 1.25 M collisions answers in milliseconds.
"""
import time

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from lib.db import query
from lib.labels import LIGHT, ROAD_TYPE, ROAD_USER_FILTER, SEVERITY, SURFACE, WEATHER, label

PLACES = {   # approximate city-centre points, handy for a demo
    "London - Trafalgar Square": (51.5080, -0.1281),
    "London - Oxford Circus": (51.5152, -0.1419),
    "Birmingham - New Street": (52.4778, -1.8990),
    "Manchester - Piccadilly Gardens": (53.4808, -2.2364),
    "Leeds - City Square": (53.7960, -1.5464),
    "Liverpool - Lime Street": (53.4074, -2.9773),
    "Bristol - The Centre": (51.4545, -2.5970),
    "Newcastle - Grey's Monument": (54.9744, -1.6131),
    "Sheffield - Town Hall": (53.3807, -1.4701),
    "Cardiff - Queen Street": (51.4821, -3.1752),
    "Glasgow - George Square": (55.8610, -4.2502),
    "Edinburgh - Princes Street": (55.9520, -3.1960),
}
SEV_HEX = {1: "#7f1d1d", 2: "#e15759", 3: "#f28e2b"}
MAX_POINTS_ON_MAP = 1500

st.title("Search collisions around a place")
st.caption("Choose a point, a radius and filters: the collisions are retrieved from PostGIS and ranked, "
           "most severe first, then closest, then most recent.")

ss = st.session_state
if "search_point" not in ss:
    ss.search_point = PLACES["London - Trafalgar Square"]
if "search_target" in ss:                       # sent by the map page ("search around this hotspot")
    ss.search_point = ss.pop("search_target")
for k, v in zip(("lat_in", "lon_in"), ss.search_point):
    ss[k] = round(v, 5)


def jump_to_place():
    if ss.place_in in PLACES:
        ss.search_point = PLACES[ss.place_in]


def set_coordinates():
    ss.search_point = (ss.lat_in, ss.lon_in)


# ------------------------------------------------------------------ query inputs
with st.sidebar:
    st.header("Search")
    st.selectbox("Jump to a place", ["-"] + list(PLACES), key="place_in", on_change=jump_to_place)
    st.number_input("Latitude", 49.0, 61.0, key="lat_in", format="%.5f", step=0.001, on_change=set_coordinates)
    st.number_input("Longitude", -8.5, 2.0, key="lon_in", format="%.5f", step=0.001, on_change=set_coordinates)
    radius = st.slider("Radius (m)", 100, 2000, 500, step=50)
    years = st.slider("Years", 2015, 2025, (2015, 2025), key="search_years")
    sev = st.multiselect("Severity", ["Fatal", "Serious", "Slight"], default=["Fatal", "Serious", "Slight"])
    road_user = st.selectbox("Road user", list(ROAD_USER_FILTER), key="search_user")

lat, lon = ss.search_point
sev_codes = [k for k, v in SEVERITY.items() if v in sev] or [1, 2, 3]

t = time.perf_counter()
res = query(f"""
    SELECT n.rank_no, n.accident_index, n.accident_ts, n.accident_severity, n.distance_m, n.speed_limit,
           n.number_of_vehicles, n.number_of_casualties, n.cluster_id, n.longitude, n.latitude,
           c.road_type, c.light_conditions, c.weather_conditions, c.road_surface_conditions,
           c.pedestrian_involved, c.has_bicycle, c.has_motorcycle
    FROM collisions_near(:lon, :lat, :r, :y0, :y1) n JOIN collision c USING (accident_index)
    WHERE n.accident_severity = ANY(:sev) AND {ROAD_USER_FILTER[road_user]}
    ORDER BY n.rank_no""", lon=lon, lat=lat, r=float(radius), y0=years[0], y1=years[1], sev=sev_codes)
ms = 1000 * (time.perf_counter() - t)
res["rank"] = range(1, len(res) + 1)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Collisions found", f"{len(res):,}")
m2.metric("Fatal", f"{(res.accident_severity == 1).sum():,}")
m3.metric("Serious", f"{(res.accident_severity == 2).sum():,}")
m4.metric("Inside a hotspot", f"{(res.cluster_id >= 0).mean():.0%}" if len(res) else "-")
st.caption(f"{lat:.5f}, {lon:.5f} · radius {radius} m · {years[0]}-{years[1]} · answered in {ms:.0f} ms "
           "(includes the dashboard's cache: a repeated search is instant)")

# ------------------------------------------------------------------ map: click to move the search point
fmap = folium.Map(location=[lat, lon], zoom_start=15 if radius <= 600 else 14, tiles="OpenStreetMap")
folium.Circle([lat, lon], radius=radius, color="#1f3b57", weight=2, fill=True, fill_opacity=0.05).add_to(fmap)
folium.Marker([lat, lon], tooltip="Search point").add_to(fmap)
for r in res.head(MAX_POINTS_ON_MAP).itertuples():
    folium.CircleMarker([r.latitude, r.longitude], radius=6 if r.accident_severity < 3 else 4,
                        color=SEV_HEX[r.accident_severity], fill=True, fill_opacity=0.8, weight=0,
                        tooltip=f"#{r.rank} · {SEVERITY[r.accident_severity]} · {r.accident_ts:%d %b %Y %H:%M} "
                                f"· {r.distance_m:.0f} m").add_to(fmap)
out = st_folium(fmap, height=480, use_container_width=True, returned_objects=["last_clicked"], key="search_map")
st.caption("Click anywhere on the map to search there. Dark red = fatal, red = serious, orange = slight."
           + (f" Only the first {MAX_POINTS_ON_MAP:,} ranked results are drawn." if len(res) > MAX_POINTS_ON_MAP else ""))
click = (out or {}).get("last_clicked")
if click and (round(click["lat"], 5), round(click["lng"], 5)) != (round(lat, 5), round(lon, 5)) \
        and click != ss.get("last_click_used"):
    ss.last_click_used = click
    ss.search_point = (click["lat"], click["lng"])
    st.rerun()

# ------------------------------------------------------------------ ranked results
st.subheader("Ranked results")
if res.empty:
    st.info("No collision matches. Try a larger radius or wider filters.")
    st.stop()
table = pd.DataFrame({
    "Rank": res["rank"],
    "Severity": res.accident_severity.map(SEVERITY),
    "Distance (m)": res.distance_m.round(0).astype(int),
    "Date": res.accident_ts.dt.strftime("%Y-%m-%d %H:%M"),
    "Speed limit": res.speed_limit,
    "Vehicles": res.number_of_vehicles,
    "Casualties": res.number_of_casualties,
    "Road": res.road_type.map(lambda v: label(ROAD_TYPE, v)),
    "Light": res.light_conditions.map(lambda v: label(LIGHT, v)),
    "Weather": res.weather_conditions.map(lambda v: label(WEATHER, v)),
    "Surface": res.road_surface_conditions.map(lambda v: label(SURFACE, v)),
    "Pedestrian": res.pedestrian_involved.map({1: "yes", 0: ""}),
    "Hotspot": res.cluster_id.where(res.cluster_id >= 0).astype("Int64"),
    "Collision id": res.accident_index,
})
st.dataframe(table, hide_index=True, use_container_width=True, height=420)
st.download_button("Download results (CSV)", table.to_csv(index=False).encode(),
                   file_name=f"collisions_{lat:.4f}_{lon:.4f}_{radius}m.csv", mime="text/csv")
