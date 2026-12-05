"use client";

// A Leaflet map owned by one component's Effects.
//
// Next.js (Cache Components) hides a page with React <Activity> when you navigate away instead of
// unmounting it, and runs Effect cleanups. react-leaflet keeps its map in state created by a ref
// callback, so a hidden-then-shown page reuses a removed map and crashes. Here the map is created in
// an Effect and removed in its cleanup: hiding the page removes the map, showing it creates a new one
// at the same place. Layers are added by the calling component's own Effects, declared after this
// hook, so they always run after the map exists and read it from mapRef.
import L from "leaflet";
import { useEffect, useRef } from "react";
import { GB_CENTER, GB_ZOOM } from "@/lib/format";

// Leaflet 1.9 bug: the canvas renderer can run a redraw that was scheduled before its canvas was
// destroyed (when a map is removed), which throws "reading 'clearRect'". Skip redraws without a canvas.
type CanvasInternals = { _ctx?: CanvasRenderingContext2D; _redraw: () => void; _redrawRequest: number | null };
const canvasProto = L.Canvas.prototype as unknown as CanvasInternals;
if (!(canvasProto._redraw as { patched?: boolean }).patched) {
  const redraw = canvasProto._redraw;
  const safe = function (this: CanvasInternals) {
    if (!this._ctx) {
      this._redrawRequest = null;
      return;
    }
    redraw.call(this);
  };
  (safe as { patched?: boolean }).patched = true;
  canvasProto._redraw = safe;
}

// Same family of bug: a zoom animation ends 250 ms after it starts (a timer), and if the map was removed
// meanwhile, Leaflet reads the position of a pane that no longer exists ("reading '_leaflet_pos'").
type MapInternals = { _mapPane?: HTMLElement; _animatingZoom?: boolean; _onZoomTransitionEnd: () => void };
const mapProto = L.Map.prototype as unknown as MapInternals;
if (!(mapProto._onZoomTransitionEnd as { patched?: boolean }).patched) {
  const end = mapProto._onZoomTransitionEnd;
  const safeEnd = function (this: MapInternals) {
    if (!this._mapPane) {
      this._animatingZoom = false;
      return;
    }
    end.call(this);
  };
  (safeEnd as { patched?: boolean }).patched = true;
  mapProto._onZoomTransitionEnd = safeEnd;
}

const OSM_URL = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
const OSM_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

export function useLeaflet(initial: { center?: [number, number]; zoom?: number } = {}) {
  const divRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const viewRef = useRef<{ center: L.LatLngExpression; zoom: number }>({
    center: initial.center ?? GB_CENTER,
    zoom: initial.zoom ?? GB_ZOOM,
  });

  useEffect(() => {
    const host = divRef.current;
    if (!host) return;
    // Each map gets its own inner element, so a new map never reuses the container of one being removed.
    const el = document.createElement("div");
    el.style.cssText = "position:absolute;inset:0";
    host.appendChild(el);
    const map = L.map(el, { preferCanvas: true });
    L.tileLayer(OSM_URL, { attribution: OSM_ATTRIBUTION, maxZoom: 19 }).addTo(map);
    L.control.scale({ imperial: false }).addTo(map);
    map.setView(viewRef.current.center, viewRef.current.zoom);
    mapRef.current = map;
    return () => {
      viewRef.current = { center: map.getCenter(), zoom: map.getZoom() }; // restored when shown again
      mapRef.current = null;
      // The caller's layer cleanups run after this one; removing the map first would leave the canvas
      // renderer a redraw on a destroyed context. So stop animations now and remove the map just after.
      map.stop();
      setTimeout(() => {
        // Remove the shapes before the canvas renderer: a shape removed after it would schedule a redraw
        // on a canvas that no longer exists (Leaflet's map.remove() takes layers in arbitrary order).
        map.eachLayer((layer) => {
          if (!(layer instanceof L.Renderer)) map.removeLayer(layer);
        });
        map.remove();
        el.remove();
      }, 0);
    };
  }, []);

  return { divRef, mapRef };
}

/** Text for a Leaflet tooltip: escape data before putting it in HTML. */
export const esc = (s: string | number) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
