"""Prediction: (1) compare the severity risk of two collision scenarios, (2) the 2026-2028 hotspot forecast."""
import altair as alt
import pandas as pd
import streamlit as st

from lib.db import query
from lib.labels import DAY_OF_WEEK, LIGHT, ROAD_TYPE, SPEED_LIMITS, SURFACE, URBAN_RURAL, WEATHER
from lib.model import load_model, results, scenario_frame, score

st.title("Prediction")
tab_sev, tab_fc = st.tabs(["How severe would a collision be?", "Which hotspots next (2026-2028)?"])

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

        DEFAULTS = {
            "A": dict(speed=30, road=6, area=1, light=1, weather=1, surface=1, junction="At a junction",
                      vehicles=2, day=3, hour=17, month=6, motorcycle=False, bicycle=False, hgv=False,
                      bus=False, pedestrian=False, age=40),
            "B": dict(speed=60, road=6, area=2, light=6, weather=1, surface=2, junction="Not at a junction",
                      vehicles=1, day=7, hour=23, month=11, motorcycle=True, bicycle=False, hgv=False,
                      bus=False, pedestrian=False, age=22),
        }
        JUNCTION_CHOICE = {"Not at a junction": 0, "At a junction": 13, "Unknown": None}
        # 13 is the most frequent junction code in the data; the other junction codes are not labelled yet.

        def form(key: str) -> dict:
            d = DEFAULTS[key]
            st.subheader(f"Scenario {key}")
            c1, c2 = st.columns(2)
            speed = c1.select_slider("Speed limit (mph)", SPEED_LIMITS, d["speed"], key=f"{key}_speed")
            area = c2.radio("Area", [1, 2], [1, 2].index(d["area"]), format_func=URBAN_RURAL.get,
                            horizontal=True, key=f"{key}_area")
            road = c1.selectbox("Road type", list(ROAD_TYPE), list(ROAD_TYPE).index(d["road"]),
                                format_func=ROAD_TYPE.get, key=f"{key}_road")
            junction = c2.selectbox("Junction", list(JUNCTION_CHOICE), list(JUNCTION_CHOICE).index(d["junction"]),
                                    key=f"{key}_junction")
            light = c1.selectbox("Light", list(LIGHT), list(LIGHT).index(d["light"]), format_func=LIGHT.get,
                                 key=f"{key}_light")
            weather = c2.selectbox("Weather", list(WEATHER), list(WEATHER).index(d["weather"]),
                                   format_func=WEATHER.get, key=f"{key}_weather")
            surface = c1.selectbox("Road surface", list(SURFACE), list(SURFACE).index(d["surface"]),
                                   format_func=SURFACE.get, key=f"{key}_surface")
            vehicles = c2.number_input("Vehicles involved", 1, 10, d["vehicles"], key=f"{key}_vehicles")
            day = c1.selectbox("Day", list(DAY_OF_WEEK), list(DAY_OF_WEEK).index(d["day"]),
                               format_func=DAY_OF_WEEK.get, key=f"{key}_day")
            hour = c2.slider("Hour", 0, 23, d["hour"], key=f"{key}_hour")
            month = c1.slider("Month", 1, 12, d["month"], key=f"{key}_month")
            age = c2.slider("Youngest driver's age", 17, 90, d["age"], key=f"{key}_age")
            st.markdown("Involved:")
            f = st.columns(5)
            flags = {k: f[i].checkbox(k.capitalize() if k != "hgv" else "HGV", d[k], key=f"{key}_{k}")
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
            y=alt.Y("Scenario:N", title=None), color=alt.Color("Scenario:N", scale=alt.Scale(range=["#9ecae9", "#e15759"])),
            row=alt.Row("Outcome:N", title=None), tooltip=["Scenario", "Outcome", alt.Tooltip("Percentile:Q", format=".0f")]
        ).properties(height=70), use_container_width=True)

        with st.expander("How to read this, and what the model can and cannot do"):
            sev = results("severity_model_results").get("test_results", {}).get("Gradient boosting", {})
            st.markdown(f"""
- **Relative, not a probability.** The model was trained with class weights so that it does not ignore the
  rare fatal cases, so its raw scores are inflated. We show where a scenario ranks among the
  {ref['n']:,} real collisions of {ref['years']} instead. "Typical" = the median collision.
- **It assumes a collision happens.** It does not say how likely a crash is, only how severe it would be.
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

    n = st.slider("Show the top", 10, 100, 20, step=10)
    top_fc = query("""
        SELECT forecast_rank, cluster_id, district, risk_level, round(forecast_score_per_year::numeric, 2) AS fc,
               n_accidents, n_fatal, n_serious
        FROM hotspot WHERE forecast_rank IS NOT NULL ORDER BY forecast_rank LIMIT :n""", n=n)
    top_fc.columns = ["Forecast rank", "Hotspot", "District", "Risk level (past)",
                      "Forecast score / year", "Collisions 2015-2025", "Fatal", "Serious"]
    st.dataframe(top_fc, hide_index=True, use_container_width=True,
                 column_config={"Hotspot": st.column_config.NumberColumn(format="%d"),
                                "Forecast rank": st.column_config.NumberColumn(format="%d")})
    st.caption("Forecast ranks are among the 12,760 hotspots active in 2021-2025; 7,746 of them match a hotspot "
               "of the map (532 of the 539 Critical ones). Hotspots inactive since 2021 have no forecast.")
