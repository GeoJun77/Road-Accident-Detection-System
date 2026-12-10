"use client";

import dynamic from "next/dynamic";
import { useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import type { SearchPoint } from "@/components/maps/SearchMap";
import { Caption, Card, Chips, ErrorBox, Field, Metric, PageHeader, Select, Spinner, YearRange } from "@/components/ui";
import { apiPath, getJSON, useApi } from "@/lib/api";
import { fmt, formatDate, SEVERITY_COLOR, SEVERITY_NAME } from "@/lib/format";
import { label, useMeta } from "@/lib/meta";

const SearchMap = dynamic(() => import("@/components/maps/SearchMap"), {
  ssr: false,
  loading: () => <div className="grid h-full place-items-center text-sm text-slate-500">Loading the map…</div>,
});

/** Approximate city-centre points, handy for a demo. */
const PLACES: Record<string, [number, number]> = {
  "London · Trafalgar Square": [51.508, -0.1281],
  "London · Oxford Circus": [51.5152, -0.1419],
  "Birmingham · New Street": [52.4778, -1.899],
  "Manchester · Piccadilly Gardens": [53.4808, -2.2364],
  "Leeds · City Square": [53.796, -1.5464],
  "Liverpool · Lime Street": [53.4074, -2.9773],
  "Bristol · The Centre": [51.4545, -2.597],
  "Newcastle · Grey's Monument": [54.9744, -1.6131],
  "Sheffield · Town Hall": [53.3807, -1.4701],
  "Cardiff · Queen Street": [51.4821, -3.1752],
  "Glasgow · George Square": [55.861, -4.2502],
  "Edinburgh · Princes Street": [55.952, -3.196],
};
const DEFAULT_POINT = PLACES["London · Trafalgar Square"];
const PAGE_SIZE = 50;
const MAX_ON_MAP = 1500;

type Result = SearchPoint & {
  speed_limit: number | null;
  number_of_vehicles: number;
  number_of_casualties: number;
  cluster_id: number;
  road_type: number | null;
  light_conditions: number | null;
  weather_conditions: number | null;
  road_surface_conditions: number | null;
  pedestrian_involved: number;
  has_bicycle: number;
  has_motorcycle: number;
};
type SearchResponse = {
  elapsed_ms: number;
  total: number;
  fatal: number;
  serious: number;
  in_hotspot: number;
  results: Result[];
};

const round5 = (x: number) => Math.round(x * 1e5) / 1e5;

function pointFromParams(p: URLSearchParams): [number, number] | null {
  const lat = Number(p.get("lat"));
  const lon = Number(p.get("lon"));
  return p.has("lat") && p.has("lon") && lat >= 49 && lat <= 61 && lon >= -8.7 && lon <= 2 ? [lat, lon] : null;
}

export function SearchView() {
  const { meta } = useMeta();
  const params = useSearchParams();
  const paramsKey = params.toString();

  const [point, setPoint] = useState<[number, number]>(() => pointFromParams(params) ?? DEFAULT_POINT);
  const [radius, setRadius] = useState(() => Math.min(2000, Math.max(100, Number(params.get("radius")) || 500)));
  const [years, setYears] = useState<[number, number]>([2015, 2025]);
  const [severity, setSeverity] = useState<number[]>([1, 2, 3]);
  const [roadUser, setRoadUser] = useState("all");
  const [page, setPage] = useState(0);

  // A link from the map page (?lat=&lon=) arrives while this page may already be mounted (kept hidden by
  // Next.js): adopt the new point when the URL changes. State adjusted during render, as React recommends.
  const [seenParams, setSeenParams] = useState(paramsKey);
  if (paramsKey !== seenParams) {
    setSeenParams(paramsKey);
    const p = pointFromParams(params);
    if (p) {
      setPoint(p);
      setPage(0);
      if (params.get("radius")) setRadius(Math.min(2000, Math.max(100, Number(params.get("radius")) || 500)));
    }
  }

  const res = useApi<SearchResponse>(
    apiPath("/search", {
      lat: point[0],
      lon: point[1],
      radius,
      y0: years[0],
      y1: years[1],
      severity,
      road_user: roadUser,
    }),
  );
  const data = res.data;
  const pages = data ? Math.ceil(data.results.length / PAGE_SIZE) : 0;
  const rows = data?.results.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE) ?? [];
  const onMap = useMemo(() => data?.results.slice(0, MAX_ON_MAP) ?? [], [data]);

  // the query lives in the URL (?lat=&lon=&radius=) so a search can be shared or bookmarked
  const syncUrl = (lat: number, lon: number, r: number) => {
    const url = new URL(window.location.href);
    url.searchParams.set("lat", String(lat));
    url.searchParams.set("lon", String(lon));
    url.searchParams.set("radius", String(r));
    window.history.replaceState(null, "", url);
  };
  const move = (lat: number, lon: number) => {
    const p: [number, number] = [round5(lat), round5(lon)];
    setPoint(p);
    setPage(0);
    syncUrl(p[0], p[1], radius);
  };
  const L = meta?.labels;
  // the city list shows the city whose centre is the current point, and "Choose…" once the point moves away
  const city = Object.keys(PLACES).find((k) => PLACES[k][0] === point[0] && PLACES[k][1] === point[1]) ?? "";

  function downloadCsv() {
    if (!data) return;
    const head = ["rank", "severity", "distance_m", "date", "speed_limit", "vehicles", "casualties", "road",
      "light", "weather", "surface", "pedestrian", "hotspot", "collision_id", "lat", "lon"];
    const lines = data.results.map((r) =>
      [r.rank, SEVERITY_NAME[r.accident_severity], Math.round(r.distance_m), r.accident_ts.replace("T", " ").slice(0, 16),
        r.speed_limit ?? "", r.number_of_vehicles, r.number_of_casualties, label(L?.road_type, r.road_type),
        label(L?.light, r.light_conditions), label(L?.weather, r.weather_conditions),
        label(L?.surface, r.road_surface_conditions), r.pedestrian_involved ? "yes" : "",
        r.cluster_id >= 0 ? r.cluster_id : "", r.accident_index, r.lat, r.lon]
        .map((v) => (/[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : v))
        .join(","),
    );
    const blob = new Blob([[head.join(","), ...lines].join("\n")], { type: "text/csv" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `collisions_${point[0].toFixed(4)}_${point[1].toFixed(4)}_${radius}m.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  return (
    <>
      <PageHeader title="Search collisions around a place">
        The retrieval component: choose a point, a radius and filters. PostGIS selects the collisions inside the circle
        with a spatial index, then ranks them: most severe first, then closest, then most recent.
      </PageHeader>

      <div className="grid gap-4 lg:grid-cols-[260px_1fr]">
        <Card className="h-fit space-y-4">
          <PlaceSearch point={point} onPick={move} />
          <Field label="Or jump to a city centre">
            <Select
              value={city}
              onChange={(k: string) => k && move(...PLACES[k])}
              options={[{ value: "", label: "Choose…" }, ...Object.keys(PLACES).map((k) => ({ value: k, label: k }))]}
            />
          </Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="Latitude">
              <CoordInput value={point[0]} min={49} max={61} onCommit={(v) => move(v, point[1])} />
            </Field>
            <Field label="Longitude">
              <CoordInput value={point[1]} min={-8.7} max={2} onCommit={(v) => move(point[0], v)} />
            </Field>
          </div>
          <Field label={`Radius: ${radius} m`}>
            <input
              type="range"
              min={100}
              max={2000}
              step={50}
              value={radius}
              onChange={(e) => {
                setRadius(Number(e.target.value));
                setPage(0);
                syncUrl(point[0], point[1], Number(e.target.value));
              }}
              className="w-full accent-slate-800"
            />
          </Field>
          <Field label="Years">
            <YearRange value={years} onChange={(y) => { setYears(y); setPage(0); }} />
          </Field>
          <Field label="Severity">
            <Chips
              options={[1, 2, 3].map((s) => ({ value: s, label: SEVERITY_NAME[s] }))}
              value={severity}
              onChange={(s) => { setSeverity(s); setPage(0); }}
              colors={SEVERITY_COLOR}
            />
          </Field>
          <Field label="Road user">
            <Select
              value={roadUser}
              onChange={(v) => { setRoadUser(v); setPage(0); }}
              options={(meta?.road_users ?? [{ key: "all", label: "All collisions" }]).map((o) => ({ value: o.key, label: o.label }))}
            />
          </Field>
        </Card>

        <div className="min-w-0 space-y-4">
          <ErrorBox error={res.error} />
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Metric label="Collisions found" value={data ? fmt(data.total) : "…"} />
            <Metric label="Fatal" value={data ? fmt(data.fatal) : "…"} accent={SEVERITY_COLOR[1]} />
            <Metric label="Serious" value={data ? fmt(data.serious) : "…"} accent={SEVERITY_COLOR[2]} />
            <Metric
              label="Inside a hotspot"
              value={data ? (data.total ? `${Math.round((100 * data.in_hotspot) / data.total)}%` : "–") : "…"}
            />
          </div>
          <div className="relative h-[480px] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <SearchMap point={point} radius={radius} results={onMap} onPick={move} />
            {res.loading && (
              <div className="absolute right-3 top-3 z-[500] rounded-md bg-white/90 px-2 py-1 shadow">
                <Spinner label="Searching…" />
              </div>
            )}
          </div>
          <Caption>
            {point[0].toFixed(5)}, {point[1].toFixed(5)} · radius {radius} m · {years[0]}-{years[1]}
            {data && <> · answered by the database in <b>{Math.round(data.elapsed_ms)} ms</b></>}. Click anywhere on the
            map to search there. Dark red = fatal, red = serious, orange = slight.
            {data && data.total > MAX_ON_MAP && ` Only the first ${fmt(MAX_ON_MAP)} ranked results are drawn.`}
          </Caption>

          <Card>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-800">Ranked results</h2>
              <div className="flex items-center gap-2">
                <Pager page={page} pages={pages} onPage={setPage} />
                <button
                  type="button"
                  onClick={downloadCsv}
                  disabled={!data?.total}
                  className="rounded-md border border-slate-300 px-2.5 py-1 text-xs font-medium hover:bg-slate-50 disabled:opacity-40"
                >
                  Download CSV
                </button>
              </div>
            </div>
            {data && !data.total ? (
              <p className="text-sm text-slate-500">No collision matches. Try a larger radius or wider filters.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full whitespace-nowrap text-left text-sm">
                  <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <tr>
                      {["#", "Severity", "Distance", "Date", "Speed", "Vehicles", "Casualties", "Road", "Light",
                        "Weather", "Surface", "Pedestrian", "Hotspot"].map((h) => (
                        <th key={h} className="px-2 py-2 font-medium">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r) => (
                      <tr key={r.accident_index} className="border-b border-slate-100 hover:bg-slate-50">
                        <td className="px-2 py-1.5 tabular-nums text-slate-500">{r.rank}</td>
                        <td className="px-2 py-1.5">
                          <span className="inline-flex items-center gap-1.5">
                            <span className="h-2.5 w-2.5 rounded-full" style={{ background: SEVERITY_COLOR[r.accident_severity] }} />
                            {SEVERITY_NAME[r.accident_severity]}
                          </span>
                        </td>
                        <td className="px-2 py-1.5 tabular-nums">{Math.round(r.distance_m)} m</td>
                        <td className="px-2 py-1.5 tabular-nums">{formatDate(r.accident_ts)}</td>
                        <td className="px-2 py-1.5 tabular-nums">{r.speed_limit ?? "–"}</td>
                        <td className="px-2 py-1.5 tabular-nums">{r.number_of_vehicles}</td>
                        <td className="px-2 py-1.5 tabular-nums">{r.number_of_casualties}</td>
                        <td className="px-2 py-1.5">{label(L?.road_type, r.road_type)}</td>
                        <td className="px-2 py-1.5">{label(L?.light, r.light_conditions)}</td>
                        <td className="px-2 py-1.5">{label(L?.weather, r.weather_conditions)}</td>
                        <td className="px-2 py-1.5">{label(L?.surface, r.road_surface_conditions)}</td>
                        <td className="px-2 py-1.5">{r.pedestrian_involved ? "yes" : ""}</td>
                        <td className="px-2 py-1.5 tabular-nums">{r.cluster_id >= 0 ? r.cluster_id : ""}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}

/** A number box that only searches when the user leaves the field or presses Enter. */
function CoordInput({ value, min, max, onCommit }: { value: number; min: number; max: number; onCommit: (v: number) => void }) {
  const [text, setText] = useState(String(value));
  const [seen, setSeen] = useState(value);
  if (value !== seen) {
    setSeen(value);
    setText(String(value));
  }
  const commit = () => {
    const v = Number(text);
    if (Number.isFinite(v) && v >= min && v <= max) onCommit(v);
    else setText(String(value));
  };
  return (
    <input
      type="number"
      step={0.001}
      value={text}
      onChange={(e) => setText(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => e.key === "Enter" && commit()}
      className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm tabular-nums shadow-sm focus:border-slate-500 focus:outline-none"
    />
  );
}

function Pager({ page, pages, onPage }: { page: number; pages: number; onPage: (p: number) => void }) {
  if (pages <= 1) return null;
  return (
    <div className="flex items-center gap-1 text-xs text-slate-600">
      <button type="button" disabled={page === 0} onClick={() => onPage(page - 1)} className="rounded border border-slate-300 px-2 py-1 disabled:opacity-40">
        ←
      </button>
      <span className="tabular-nums">
        {page + 1} / {pages}
      </span>
      <button type="button" disabled={page >= pages - 1} onClick={() => onPage(page + 1)} className="rounded border border-slate-300 px-2 py-1 disabled:opacity-40">
        →
      </button>
    </div>
  );
}

type GeoHit = { name: string; detail: string; lat: number; lon: number };

/** Postcode or place name -> point, through /api/geocode (postcodes.io). */
function PlaceSearch({ point, onPick }: { point: [number, number]; onPick: (lat: number, lon: number) => void }) {
  const [q, setQ] = useState("");
  const [state, setState] = useState<{ hits?: GeoHit[]; error?: string; busy?: boolean }>({});
  // the point the box last sent to the map: once the point moves elsewhere (map click, city, coordinates),
  // the place name no longer describes it and the box is emptied. State adjusted during render.
  const [sent, setSent] = useState<string | null>(null);
  const here = `${point[0]},${point[1]}`;
  if (sent !== null && sent !== here) {
    setSent(null);
    setQ("");
    setState({});
  }

  function pick(h: GeoHit) {
    setQ(h.name);
    setState({});
    setSent(`${round5(h.lat)},${round5(h.lon)}`);
    onPick(h.lat, h.lon);
  }

  async function find(e: React.FormEvent) {
    e.preventDefault();
    if (q.trim().length < 2) return;
    setState({ busy: true });
    try {
      const hits = await getJSON<GeoHit[]>(apiPath("/geocode", { q: q.trim() }));
      if (hits.length === 1) pick(hits[0]);
      else setState({ hits });
    } catch (err) {
      setState({ error: (err as Error).message });
    }
  }

  return (
    <Field label="Postcode or place" hint="A UK postcode (SW1A 1AA), a postcode district (M1) or a town. Looked up with postcodes.io.">
      <form onSubmit={find} className="flex gap-2">
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="e.g. SW1A 1AA or Leeds"
          maxLength={60}
          className="min-w-0 flex-1 rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm"
        />
        <button type="submit" disabled={state.busy} className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50">
          {state.busy ? "…" : "Find"}
        </button>
      </form>
      {state.error && <p className="mt-1 text-xs text-red-700">{state.error}</p>}
      {state.hits && state.hits.length === 0 && <p className="mt-1 text-xs text-slate-500">Nothing found in Great Britain.</p>}
      {state.hits && state.hits.length > 1 && (
        <ul className="mt-1 max-h-48 space-y-0.5 overflow-y-auto">
          {state.hits.map((h) => (
            <li key={`${h.name}${h.lat}${h.lon}`}>
              <button
                type="button"
                onClick={() => pick(h)}
                className="w-full rounded px-1.5 py-1 text-left text-xs hover:bg-slate-100"
              >
                <span className="font-medium text-slate-800">{h.name}</span> <span className="text-slate-500">{h.detail}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Field>
  );
}
