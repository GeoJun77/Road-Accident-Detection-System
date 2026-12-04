"""Road Accident Hotspots - Streamlit dashboard.

Run from the repo root:   streamlit run dashboard/app.py
"""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.db import check_connection  # noqa: E402

st.set_page_config(page_title="GB Road Accident Hotspots", page_icon="🚦", layout="wide")

error = check_connection()
if error:
    st.error("The database is not reachable. Start it with `docker compose up -d`, load it with "
             "`python pipeline/05_load_db.py`, then reload this page.")
    st.caption(error)
    st.stop()

pages = [
    st.Page("views/map.py", title="Hotspot map", icon="🗺️", default=True),
    st.Page("views/search.py", title="Search", icon="🔎"),
    st.Page("views/statistics.py", title="Statistics", icon="📊"),
    st.Page("views/prediction.py", title="Prediction", icon="🎯"),
    st.Page("views/method.py", title="Method & limits", icon="📘"),
]
nav = st.navigation(pages)
with st.sidebar:
    st.caption("UK STATS19 road safety data, 2015-2025 · Department for Transport · "
               "Open Government Licence v3.0")
nav.run()
