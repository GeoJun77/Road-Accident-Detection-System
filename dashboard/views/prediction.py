"""Prediction: (1) compare the severity risk of two collision scenarios, (2) the 2026-2028 hotspot forecast."""
import altair as alt
import folium
import numpy as np
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from lib.db import hotspot_counts, query
from lib.labels import (DAY_OF_WEEK, JUNCTION, LIGHT, RISK_COLOR, ROAD_TYPE, SPEED_LIMITS, SURFACE, URBAN_RURAL,
                        WEATHER, district_name)
from lib.maps import base_map, clicked_point, hex_color, view_for
from lib.model import load_model, results, scenario_frame, score

LOCAL_RADIUS_M = 300
SCENARIO_HEX = {"A": "#2563eb", "B": "#b91c1c"}

st.title("Prediction")
tab_sev, tab_fc = st.tabs(["How severe would a collision be?", "Which hotspots next (2026-2028)?"])
ss = st.session_state

# ====================================================================== severity scenarios
with tab_sev:
    model = load_model()
    if model is None or "reference" not in model:
        st.warning("The severity model is not available here. Run `python pipeline/06_severity_model.py` "
                   "(or set SEVERITY_MODEL_PATH) and reload the page.")
    else:
        st.caption("Describe two collisions and compare them. The gradient-boosting model (trained on "
                   "2015-2022, tested on 2023-2025) only uses what is known at the scene. The result is a "
                   "**relative** risk: how this scenario ranks among real collisions from the test years.")

        JUNCTION_CHOICE = {**{v: k for k, v in JUNCTION.items()}, "Unknown": None}
        DEFAULTS = {
            "A": dict(speed=30, road=6, area=1, light=1, weather=1, surface=1, junction="T or staggered junction",
                      vehicles=2, day=3, hour=17, month=6, motorcycle=False, bicycle=False, hgv=False,
                      bus=False, pedestrian=False, age=40),
            "B": dict(speed=60, road=6, area=2, light=6, weather=1, surface=2, junction="Not at a junction",
                      vehicles=1, day=7, hour=23, month=11, motorcycle=True, bicycle=False, hgv=False,
                      bus=False, pedestrian=False, age=22),
        }
        for key, d in DEFAULTS.items():          # widget values live in session state, so a map click can set them
            for field, v in d.items():
                ss.setdefault(f"{key}_{field}", v)

        # ------------------------------------------------------------------ map: place a scenario on a real road
        st.subheader("Place the scenarios on the map (optional)")
        target = st.radio("A click on the map places", ["A", "B"], horizontal=True, key="pred_target",
                          format_func=lambda k: f"Scenario {k}")
        placed = {k: ss[f"{k}_loc"] for k in "AB" if f"{k}_loc" in ss}
        if placed:
            lats = [p["lat"] for p in placed.values()]
            lons = [p["lon"] for p in placed.values()]
            fmap = base_map((float(np.mean(lats)), float(np.mean(lons))), 14)
            if len(placed) == 2:                 # show both scenarios, wherever they are
                fmap.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]], padding=(40, 40), max_zoom=14)
        else:
            fmap = base_map()
        for k, p in placed.items():
            folium.Circle([p["lat"], p["lon"]], radius=LOCAL_RADIUS_M, color=SCENARIO_HEX[k], weight=2,
                          fill=True, fill_opacity=0.08).add_to(fmap)
            folium.Marker([p["lat"], p["lon"]], tooltip=f"Scenario {k}", icon=folium.DivIcon(
                html=f'<div style="background:{SCENARIO_HEX[k]};color:white;font-weight:700;border-radius:50%;'
                     f'width:26px;height:26px;line-height:26px;text-align:center;border:2px solid white;'
                     f'transform:translate(-13px,-13px)">{k}</div>')).add_to(fmap)
        out = st_folium(fmap, height=380, use_container_width=True, returned_objects=["last_clicked"],
                        key="prediction_map")
        st.caption(f"Click a place: the scenario takes the speed limit, road type, area and junction most often "
                   f"recorded within {LOCAL_RADIUS_M} m there, and shows what really happened at that place.")

        click = clicked_point(out, "pred_last_click")
        if click:
            lat, lon = click
            loc = query("""
                SELECT count(*) AS n, avg((accident_severity <= 2)::int) AS ksi,
                       count(*) FILTER (WHERE accident_severity = 1) AS fatal,
                       mode() WITHIN GROUP (ORDER BY speed_limit) AS speed,
                       mode() WITHIN GROUP (ORDER BY road_type) AS road,
                       mode() WITHIN GROUP (ORDER BY urban_or_rural_area) AS area,
                       mode() WITHIN GROUP (ORDER BY junction_detail) AS junction
                FROM collision
                WHERE ST_DWithin(geom, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :r)""",
                        lon=lon, lat=lat, r=float(LOCAL_RADIUS_M)).iloc[0]
            info = {"lat": lat, "lon": lon, "n": int(loc.n)}
            if loc.n:
                info.update(ksi=float(loc.ksi), fatal=int(loc.fatal))
                if pd.notna(loc.speed):
                    ss[f"{target}_speed"] = min(SPEED_LIMITS, key=lambda s: abs(s - float(loc.speed)))
                if pd.notna(loc.road) and int(loc.road) in ROAD_TYPE:
                    ss[f"{target}_road"] = int(loc.road)
                if pd.notna(loc.area) and int(loc.area) in (1, 2):
                    ss[f"{target}_area"] = int(loc.area)
                if pd.notna(loc.junction) and int(loc.junction) in JUNCTION:
                    ss[f"{target}_junction"] = JUNCTION[int(loc.junction)]
            ss[f"{target}_loc"] = info
            st.rerun()

        gb_ksi = model["reference"]["actual_ksi_rate"]
        notes = st.columns(2)
        for col, k in zip(notes, "AB"):
            p = placed.get(k)
            if not p:
                col.caption(f"Scenario {k}: not placed, the form values are used as they are.")
            elif not p["n"]:
                col.caption(f"Scenario {k} at {p['lat']:.4f}, {p['lon']:.4f}: no recorded collision within "
                            f"{LOCAL_RADIUS_M} m, road fields unchanged.")
            else:
                col.markdown(f"**Scenario {k}** at {p['lat']:.4f}, {p['lon']:.4f}: {p['n']:,} real collisions "
                             f"within {LOCAL_RADIUS_M} m in 2015-2025, **{100 * p['ksi']:.0f}%** serious or fatal "
                             f"({p['fatal']} fatal). All of GB in {model['reference']['years']}: {100 * gb_ksi:.0f}%.")

        st.divider()

        def form(key: str) -> dict:
            st.subheader(f"Scenario {key}")
            c1, c2 = st.columns(2)
            speed = c1.select_slider("Speed limit (mph)", SPEED_LIMITS, key=f"{key}_speed")
            area = c2.radio("Area", [1, 2], format_func=URBAN_RURAL.get, horizontal=True, key=f"{key}_area")
            road = c1.selectbox("Road type", list(ROAD_TYPE), format_func=ROAD_TYPE.get, key=f"{key}_road")
            junction = c2.selectbox("Junction", list(JUNCTION_CHOICE), key=f"{key}_junction")
            light = c1.selectbox("Light", list(LIGHT), format_func=LIGHT.get, key=f"{key}_light")
            weather = c2.selectbox("Weather", list(WEATHER), format_func=WEATHER.get, key=f"{key}_weather")
            surface = c1.selectbox("Road surface", list(SURFACE), format_func=SURFACE.get, key=f"{key}_surface")
            vehicles = c2.number_input("Vehicles involved", 1, 10, key=f"{key}_vehicles")
            day = c1.selectbox("Day", list(DAY_OF_WEEK), format_func=DAY_OF_WEEK.get, key=f"{key}_day")
            hour = c2.slider("Hour", 0, 23, key=f"{key}_hour")
            month = c1.slider("Month", 1, 12, key=f"{key}_month")
            age = c2.slider("Youngest driver's age", 17, 90, key=f"{key}_age")
            st.markdown("Involved:")
            f = st.columns(5)
            flags = {k: f[i].checkbox(k.capitalize() if k != "hgv" else "HGV", key=f"{key}_{k}")
                     for i, k in enumerate(["motorcycle", "bicycle", "hgv", "bus", "pedestrian"])}
            return dict(speed_limit=float(speed), urban_or_rural_area=area, road_type=road,
                        junction_detail=JUNCTION_CHOICE[junction], light_conditions=light,
                        weather_conditions=weather, road_surface_conditions=surface, number_of_vehicles=vehicles,
                        day_of_week=day, hour=hour, month=month, driver_age=age, **flags)

        left, right = st.columns(2, gap="large")
        with left:
            sa = form("A")
        with right:
            sb = form("B")
        ra, rb = score(model, scenario_frame(model, sa)), score(model, scenario_frame(model, sb))

        st.divider()
        st.subheader("Result")
        ref = model["reference"]
        m = st.columns(4)
        m[0].metric("A · serious-or-fatal risk", f"riskier than {ra['ksi_pct']:.0f}%",
                    help=f"Riskier than {ra['ksi_pct']:.0f}% of the real collisions of {ref['years']}.")
        m[1].metric("B · serious-or-fatal risk", f"riskier than {rb['ksi_pct']:.0f}%",
                    help=f"Riskier than {rb['ksi_pct']:.0f}% of the real collisions of {ref['years']}.")
        m[2].metric("A · fatal risk", f"{ra['fatal_ratio']:.1f}× typical",
                    help="Fatal score divided by the score of the median real collision.")
        m[3].metric("B · fatal risk", f"{rb['fatal_ratio']:.1f}× typical",
                    delta=f"{rb['fatal_ratio'] / ra['fatal_ratio']:.1f}× scenario A", delta_color="off")
        chart = pd.DataFrame({"Scenario": ["A", "B", "A", "B"],
                              "Outcome": ["Serious or fatal"] * 2 + ["Fatal"] * 2,
                              "Percentile": [ra["ksi_pct"], rb["ksi_pct"], ra["fatal_pct"], rb["fatal_pct"]]})
        st.altair_chart(alt.Chart(chart).mark_bar().encode(
            x=alt.X("Percentile:Q", scale=alt.Scale(domain=[0, 100]),
                    title=f"Percentile among real {ref['years']} collisions (higher = more severe)"),
            y=alt.Y("Scenario:N", title=None),
            color=alt.Color("Scenario:N", scale=alt.Scale(domain=["A", "B"], range=[SCENARIO_HEX["A"], SCENARIO_HEX["B"]])),
            row=alt.Row("Outcome:N", title=None), tooltip=["Scenario", "Outcome", alt.Tooltip("Percentile:Q", format=".0f")]
        ).properties(height=70), use_container_width=True)

        with st.expander("How to read this, and what the model can and cannot do"):
            sev = results("severity_model_results").get("test_results", {}).get("Gradient boosting", {})
            st.markdown(f"""
- **Relative, not a probability.** The model was trained with class weights so that it does not ignore the
  rare fatal cases, so its raw scores are inflated. We show where a scenario ranks among the
  {ref['n']:,} real collisions of {ref['years']} instead. "Typical" = the median collision.
- **It assumes a collision happens.** It does not say how likely a crash is, only how severe it would be.
- **The place itself is not an input.** Clicking the map only fills in the road fields from the collisions
  recorded there; the real local share of serious-or-fatal collisions is shown for comparison.
- **Test results ({ref['years']}, never seen in training):** finds {100 * sev.get('recall_fatal', 0):.0f}% of fatal
  collisions, AUC {sev.get('AUC_fatal', 0):.2f} for fatal vs the rest, but only
  {100 * sev.get('precision_fatal', 0):.1f}% of the collisions it flags as fatal are fatal. It ranks risk; it
  cannot predict a single collision. Accuracy is not shown on purpose: always answering "slight" would score
  {100 * (1 - ref['actual_ksi_rate']):.0f}%.
- **Scene-only inputs.** Casualty outcomes are never used (they would give the answer away). Vehicle age is left
  unknown here; the model handles missing values.""")

        top = results("severity_model_results").get("top_features", {})
        if top:
            st.markdown("**What drives the model overall** (drop in balanced accuracy when the input is shuffled)")
            imp = pd.DataFrame({"Input": list(top), "Importance": list(top.values())})
            imp["Input"] = imp.Input.str.replace("_", " ")
            st.altair_chart(alt.Chart(imp).mark_bar(color="#e15759").encode(
                x=alt.X("Importance:Q"), y=alt.Y("Input:N", sort="-x", title=None)), use_container_width=True)

# ====================================================================== hotspot forecast
with tab_fc:
    fr = results("hotspot_forecast_results")
    st.caption("For each hotspot active in 2021-2025, a gradient-boosting model forecasts the severity-weighted "
               "collisions per year in 2026-2028 (fatal = 10, serious = 3, slight = 1). Trained on 2015-2019 → "
               "2020-2022 and tested on 2018-2022 → 2023-2025.")
    rm = fr.get("ranking_metrics", {})
    model_rho = rm.get("Model (gradient boosting)", {}).get("spearman")
    naive_rho = rm.get("Baseline: past collision count", {}).get("spearman")
    mae = fr.get("mae", {})
    if rm:
        k = st.columns(4)
        k[0].metric("Ranking quality: model", f"{model_rho:.2f}", help="Spearman correlation on the test years.")
        k[1].metric("Ranking: past collision count", f"{naive_rho:.2f}")
        k[2].metric("Level error: model", f"{mae.get('model', 0):.2f}", help="Mean absolute error, score per year.")
        k[3].metric("Level error: 'same as the past'", f"{mae.get('same_as_past', 0):.2f}")
        st.info("**Finding:** to rank hotspots, the model does no better than simply counting past collisions. "
                "Hotspots are persistent places, and road or vehicle details add little beyond their history. "
                "The model is better at the expected level of harm.")

    n = st.slider("Show the top", 10, 200, 50, step=10)
    top_fc = query("""
        SELECT forecast_rank, cluster_id, district, risk_level, forecast_score_per_year AS fc,
               n_accidents, n_fatal, n_serious, ST_Y(geom::geometry) AS lat, ST_X(geom::geometry) AS lon
        FROM hotspot WHERE forecast_rank IS NOT NULL ORDER BY forecast_rank LIMIT :n""", n=n)
    top_fc["district_name"] = top_fc.district.map(district_name)

    fmap = base_map(*view_for(top_fc.lat, top_fc.lon))
    biggest = top_fc.fc.max()
    for r in top_fc.itertuples():
        folium.CircleMarker(
            [r.lat, r.lon], radius=float(4 + 10 * np.sqrt(r.fc / biggest)), color="#ffffff", weight=1,
            fill=True, fill_color=hex_color(RISK_COLOR.get(r.risk_level, [160, 160, 160])), fill_opacity=0.85,
            tooltip=f"<b>#{int(r.forecast_rank)} · hotspot {r.cluster_id}</b> · {r.district_name}<br>"
                    f"Forecast {r.fc:.1f} weighted collisions / year<br>Past: {r.n_accidents} collisions, "
                    f"{r.n_fatal} fatal, {r.n_serious} serious ({r.risk_level})").add_to(fmap)
    st_folium(fmap, height=480, use_container_width=True, returned_objects=[], key="forecast_map")
    st.caption("Marker size = forecast for 2026-2028; colour = past risk level (dark red = Critical). "
               "Hover a marker for its numbers. Gaps in the ranks are forecast hotspots that match no hotspot of the map.")

    table = top_fc[["forecast_rank", "cluster_id", "district_name", "risk_level", "fc", "n_accidents", "n_fatal",
                    "n_serious"]].copy()
    table["fc"] = table.fc.round(2)
    table.columns = ["Forecast rank", "Hotspot", "District", "Risk level (past)",
                     "Forecast score / year", "Collisions 2015-2025", "Fatal", "Serious"]
    st.dataframe(table, hide_index=True, use_container_width=True,
                 column_config={"Hotspot": st.column_config.NumberColumn(format="%d"),
                                "Forecast rank": st.column_config.NumberColumn(format="%d")})
    hc, n_fc = hotspot_counts(), fr.get("forecast_hotspots")
    st.caption(f"Forecast ranks are among the {f'{n_fc:,} ' if n_fc else ''}hotspots active in 2021-2025; "
               f"{hc['with_forecast']:,} of them match a hotspot of the map ({hc['critical_with_forecast']:,} of "
               f"the {hc['critical']:,} Critical ones). Hotspots inactive since 2021 have no forecast.")
