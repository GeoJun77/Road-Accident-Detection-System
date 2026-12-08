"use client";

import L from "leaflet";
import { useEffect, useRef } from "react";
import { formatDate, SEVERITY_COLOR, SEVERITY_NAME } from "@/lib/format";
import { useLeaflet } from "./useLeaflet";

export type SearchPoint = {
  rank: number;
  accident_index: string;
  accident_ts: string;
  accident_severity: 1 | 2 | 3;
  distance_m: number;
  lat: number;
  lon: number;
};

type Props = {
  point: [number, number];
  radius: number;
  results: SearchPoint[];
  onPick: (lat: number, lon: number) => void;
};

export default function SearchMap({ point, radius, results, onPick }: Props) {
  const { divRef, mapRef } = useLeaflet({ center: point, zoom: 15 });
  const onPickRef = useRef(onPick);
  useEffect(() => {
    onPickRef.current = onPick;
  }, [onPick]);

  // a click anywhere moves the search point
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const click = (e: L.LeafletMouseEvent) => onPickRef.current(e.latlng.lat, e.latlng.lng);
    map.on("click", click);
    return () => {
      map.off("click", click);
    };
  }, [mapRef]);

  // frame the search circle when the point or the radius changes (not when the page is shown again)
  const framed = useRef("");
  useEffect(() => {
    const map = mapRef.current;
    const key = `${point.join()}|${radius}`;
    if (!map || framed.current === key) return;
    framed.current = key;
    map.fitBounds(L.latLng(point).toBounds(radius * 2.2));
  }, [mapRef, point, radius]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    // slight collisions underneath, fatal on top
    const sorted = [...results].sort((a, b) => b.accident_severity - a.accident_severity);
    const layer = L.layerGroup([
      L.circle(point, { radius, color: "#1f3b57", weight: 2, fillOpacity: 0.04, interactive: false }),
      ...sorted.map((r) =>
        L.circleMarker([r.lat, r.lon], {
          radius: r.accident_severity < 3 ? 6 : 4,
          stroke: false,
          fillColor: SEVERITY_COLOR[r.accident_severity],
          fillOpacity: 0.8,
        }).bindTooltip(
          `#${r.rank} · ${SEVERITY_NAME[r.accident_severity]} · ${formatDate(r.accident_ts)} · ${Math.round(r.distance_m)} m`,
        ),
      ),
      L.circleMarker(point, { radius: 7, color: "#ffffff", weight: 3, fillColor: "#1f3b57", fillOpacity: 1 }).bindTooltip(
        "Search point",
      ),
    ]).addTo(map);
    return () => {
      layer.remove();
    };
  }, [mapRef, point, radius, results]);

  return <div ref={divRef} className="relative h-full w-full cursor-crosshair" />;
}
