"""Shared folium map helpers, so every page uses the same OpenStreetMap base map as the Search page."""
import folium

GB_CENTER = (54.4, -3.0)
GB_ZOOM = 6


def base_map(center=GB_CENTER, zoom=GB_ZOOM) -> folium.Map:
    return folium.Map(location=list(center), zoom_start=zoom, tiles="OpenStreetMap", prefer_canvas=True,
                      control_scale=True)


def hex_color(rgb) -> str:
    return "#{:02x}{:02x}{:02x}".format(*[int(v) for v in rgb[:3]])


def clicked_point(out: dict | None, key: str, what: str = "last_clicked"):
    """The new click returned by st_folium, as (lat, lon), or None if there is no new click.

    st_folium keeps returning the last click on every rerun, so a click already handled is remembered in
    session state under `key` and ignored the next time.
    """
    import streamlit as st
    click = (out or {}).get(what)
    if not click or click == st.session_state.get(key):
        return None
    st.session_state[key] = click
    return click["lat"], click["lng"]


def view_for(lats, lons, width_px: int = 500):
    """Centre and zoom that show all the points. Computed here rather than with fit_bounds, which
    goes wrong when the map is drawn in a hidden tab (Leaflet sees a zero-sized map)."""
    import math
    lats, lons = list(lats), list(lons)
    span = max(max(lons) - min(lons), 1.7 * (max(lats) - min(lats)), 0.01)   # degrees; 1.7 ~ 1/cos(54°)
    zoom = int(min(15, max(5, math.floor(math.log2(width_px * 360 / (256 * span * 1.2))))))
    return ((max(lats) + min(lats)) / 2, (max(lons) + min(lons)) / 2), zoom
