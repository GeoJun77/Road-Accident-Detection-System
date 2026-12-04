"use client";

// Leaflet reads `window` when imported, so this module is only loaded in the browser
// (next/dynamic with ssr: false, see HotspotsView).
import L from "leaflet";
import { useEffect, useRef } from "react";
import type { CollisionPoint, HeatCell, Hotspot } from "@/lib/api";
import { formatDate, GB_CENTER, GB_ZOOM, markerRadius, SEVERITY_COLOR, SEVERITY_NAME } from "@/lib/format";
import { esc, useLeaflet } from "./useLeaflet";

type Props = {
  hotspots: (Hotspot & { color: string })[];
  selected: Hotspot | null;
  collisions: CollisionPoint[];
  heat: HeatCell[] | null;
  /** Changes when the filters change: the map re-frames the hotspots shown. */
  viewKey: string;
  onSelect: (id: number) => void;
};

export default function HotspotMap({ hotspots, selected, collisions, heat, viewKey, onSelect }: Props) {
  const { divRef, mapRef } = useLeaflet();
  const onSelectRef = useRef(onSelect);
  useEffect(() => {
    onSelectRef.current = onSelect;
  }, [onSelect]);
  const selId = selected?.cluster_id ?? null;

  // ------------------------------------------------------------------ hotspot markers
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const layer = L.layerGroup(
      hotspots.map((h) => {
        const isSel = h.cluster_id === selId;
        return L.circleMarker([h.lat, h.lon], {
          radius: markerRadius(h.n_period),
          color: isSel ? "#0f172a" : "#ffffff",
          weight: isSel ? 3 : 1,
          fillColor: h.color,
          fillOpacity: 0.85,
        })
          .bindTooltip(
            `<b>Hotspot ${h.cluster_id}</b> · ${esc(h.risk_level)} · ${esc(h.district_name)}<br>` +
              `${h.n_period} collisions in the period (${h.fatal} fatal, ${h.serious} serious)<br>` +
              `Forecast 2026-2028: ${
                h.forecast_score_per_year === null ? "no forecast" : `${h.forecast_score_per_year.toFixed(1)} / year`
              }`,
          )
          .on("click", () => onSelectRef.current(h.cluster_id));
      }),
    ).addTo(map);
    return () => {
      layer.remove();
    };
  }, [mapRef, hotspots, selId]);

  // ------------------------------------------------------------------ the selected hotspot's own collisions
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !selected) return;
    const layer = L.layerGroup([
      L.circle([selected.lat, selected.lon], {
        radius: selected.diameter_m / 2 + 30,
        color: "#1f3b57",
        weight: 2,
        fill: false,
      }),
      ...collisions.map((c) =>
        L.circleMarker([c.lat, c.lon], {
          radius: c.accident_severity < 3 ? 5 : 3,
          stroke: false,
          fillColor: SEVERITY_COLOR[c.accident_severity],
          fillOpacity: 0.85,
        }).bindTooltip(`${SEVERITY_NAME[c.accident_severity]} · ${formatDate(c.accident_ts)}`),
      ),
    ]).addTo(map);
    return () => {
      layer.remove();
    };
  }, [mapRef, selected, collisions]);

  // ------------------------------------------------------------------ framing
  // Only when the selection or the filters change: showing the page again keeps the user's view.
  const framed = useRef<string | null>(null);
  useEffect(() => {
    const map = mapRef.current;
    const key = `${selId}|${viewKey}|${hotspots.length > 0}`;
    if (!map || framed.current === key) return;
    framed.current = key;
    if (selected) {
      map.setView([selected.lat, selected.lon], 16);
      return;
    }
    if (!hotspots.length) return;
    const lats = hotspots.map((h) => h.lat);
    const lons = hotspots.map((h) => h.lon);
    if (Math.max(...lats) - Math.min(...lats) > 1.5) {
      map.setView(GB_CENTER, GB_ZOOM);
    } else {
      map.fitBounds(
        [
          [Math.min(...lats), Math.min(...lons)],
          [Math.max(...lats), Math.max(...lons)],
        ],
        { padding: [40, 40], maxZoom: 14 },
      );
    }
  }, [mapRef, selId, selected, viewKey, hotspots]);

  // ------------------------------------------------------------------ heatmap of all collisions
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !heat) return;
    let layer: L.Layer | null = null;
    let cancelled = false;
    import("leaflet.heat").then(({ HeatLayer }) => {
      if (cancelled || mapRef.current !== map) return;
      const max = Math.max(1, ...heat.map((c) => c.n));
      // square root: a few city-centre cells would otherwise wash out the rest of the country
      // (its bundled types extend a different copy of L.Layer than @types/leaflet, hence the cast)
      layer = new HeatLayer(
        heat.map((c) => [c.lat, c.lon, Math.sqrt(c.n / max)] as [number, number, number]),
        // max > 1: neighbouring cells add up, so only real concentrations reach red
        { radius: 10, blur: 12, minOpacity: 0.25, max: 4, maxZoom: 10 },
      ) as unknown as L.Layer;
      map.addLayer(layer);
    });
    return () => {
      cancelled = true;
      layer?.remove();
    };
  }, [mapRef, heat]);

  return <div ref={divRef} className="relative h-full w-full" />;
}
