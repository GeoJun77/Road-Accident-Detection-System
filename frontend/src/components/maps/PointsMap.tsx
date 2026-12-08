"use client";

// A map of circles, optionally clickable: used for the scenario places and the forecast on the
// Prediction page. Framing follows `frameKey`, so showing the page again keeps the user's view.
import L from "leaflet";
import { useEffect, useRef } from "react";
import { useLeaflet } from "./useLeaflet";

export type MapCircle = {
  id: string;
  lat: number;
  lon: number;
  /** pixels when `meters` is not set */
  radius: number;
  meters?: boolean;
  color: string;
  fillOpacity?: number;
  tooltip?: string;
  /** a letter drawn in the middle (scenario A / B) */
  letter?: string;
};

type Props = {
  circles: MapCircle[];
  frameKey: string;
  onClick?: (lat: number, lon: number) => void;
  maxZoom?: number;
};

export default function PointsMap({ circles, frameKey, onClick, maxZoom = 14 }: Props) {
  const { divRef, mapRef } = useLeaflet();
  const onClickRef = useRef(onClick);
  useEffect(() => {
    onClickRef.current = onClick;
  }, [onClick]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const click = (e: L.LeafletMouseEvent) => onClickRef.current?.(e.latlng.lat, e.latlng.lng);
    map.on("click", click);
    return () => {
      map.off("click", click);
    };
  }, [mapRef]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const layers: L.Layer[] = circles.flatMap((c) => {
      const style = { color: c.meters ? c.color : "#ffffff", weight: c.meters ? 2 : 1, fillColor: c.color, fillOpacity: c.fillOpacity ?? 0.85 };
      const shape = c.meters ? L.circle([c.lat, c.lon], { ...style, radius: c.radius }) : L.circleMarker([c.lat, c.lon], { ...style, radius: c.radius });
      if (c.tooltip) shape.bindTooltip(c.tooltip);
      if (!c.letter) return [shape];
      const icon = L.divIcon({
        className: "",
        iconSize: [26, 26],
        html: `<div style="background:${c.color};color:#fff;font-weight:700;border-radius:50%;width:26px;height:26px;line-height:22px;text-align:center;border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,.4)">${c.letter}</div>`,
      });
      return [shape, L.marker([c.lat, c.lon], { icon, interactive: false })];
    });
    const group = L.layerGroup(layers).addTo(map);
    return () => {
      group.remove();
    };
  }, [mapRef, circles]);

  const framed = useRef<string | null>(null);
  useEffect(() => {
    const map = mapRef.current;
    if (!map || framed.current === frameKey || !circles.length) return;
    framed.current = frameKey;
    const b = L.latLngBounds(circles.map((c) => [c.lat, c.lon] as [number, number]));
    map.fitBounds(b.pad(0.1), { maxZoom, padding: [30, 30] });
  }, [mapRef, frameKey, circles, maxZoom]);

  return <div ref={divRef} className={`relative h-full w-full ${onClick ? "cursor-crosshair" : ""}`} />;
}
