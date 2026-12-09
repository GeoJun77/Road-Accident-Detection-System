"use client";

import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { MapCircle } from "@/components/maps/PointsMap";
import { Caption, Card, ErrorBox, Field, Metric, Note, PageHeader, Segmented, Select, Spinner, Toggle } from "@/components/ui";
import { apiPath, getJSON, postJSON, type RiskLevel, useApi } from "@/lib/api";
import { fmt, RISK_COLOR } from "@/lib/format";
import { useMeta } from "@/lib/meta";

const PointsMap = dynamic(() => import("@/components/maps/PointsMap"), {
  ssr: false,
  loading: () => <div className="grid h-full place-items-center text-sm text-slate-500">Loading the map…</div>,
});

const LOCAL_RADIUS_M = 300;
const SCENARIO_COLOR = { A: "#2563eb", B: "#b91c1c" } as const;
type Key = keyof typeof SCENARIO_COLOR;

type Scenario = {
  speed_limit: number;
  urban_or_rural_area: number;
  road_type: number;
  junction_detail: number | null;
  light_conditions: number;
  weather_conditions: number;
  road_surface_conditions: number;
  number_of_vehicles: number;
  day_of_week: number;
  hour: number;
  month: number;
  driver_age: number;
  motorcycle: boolean;
  bicycle: boolean;
  hgv: boolean;
  bus: boolean;
  pedestrian: boolean;
};
type Score = {
  ksi_pct: number;
  fatal_pct: number;
  ksi_ratio: number;
  fatal_ratio: number;
  ksi_prob?: number; // calibrated probabilities (pipeline/06b_calibrate.py), absent if not deployed
  fatal_prob?: number;
};

/** A probability as a readable percentage: 57%, 7.1%, 0.4%. */
const pct = (p: number) => `${(100 * p).toFixed(p < 0.1 ? 1 : 0)}%`;
type Area = {
  lat: number;
  lon: number;
  n: number;
  fatal: number;
  ksi_share: number | null;
  suggest: Partial<Pick<Scenario, "speed_limit" | "road_type" | "urban_or_rural_area" | "junction_detail">>;
};
type ModelInfo = {
  reference: { years: string; n: number; actual_ksi_rate: number };
  test_results: { recall_fatal?: number; AUC_fatal?: number; precision_fatal?: number };
  top_features: Record<string, number>;
};

const DEFAULTS: Record<Key, Scenario> = {
  A: { speed_limit: 30, urban_or_rural_area: 1, road_type: 6, junction_detail: 13, light_conditions: 1, weather_conditions: 1,
    road_surface_conditions: 1, number_of_vehicles: 2, day_of_week: 3, hour: 17, month: 6, driver_age: 40,
    motorcycle: false, bicycle: false, hgv: false, bus: false, pedestrian: false },
  B: { speed_limit: 60, urban_or_rural_area: 2, road_type: 6, junction_detail: 0, light_conditions: 6, weather_conditions: 1,
    road_surface_conditions: 2, number_of_vehicles: 1, day_of_week: 7, hour: 23, month: 11, driver_age: 22,
    motorcycle: true, bicycle: false, hgv: false, bus: false, pedestrian: false },
};

export function PredictionView() {
  const [tab, setTab] = useState<"severity" | "forecast">("severity");
  // The forecast tab mounts the first time it is opened: a Leaflet map created inside a hidden
  // (display: none) element measures 0 x 0 and draws nothing.
  const [forecastOpened, setForecastOpened] = useState(false);
  return (
    <>
      <PageHeader title="Prediction">
        Two models trained on past years and tested on later ones: how severe a collision would be, and which hotspots
        will see the most harm in 2026-2028.
      </PageHeader>
      <div className="mb-4">
        <Segmented
          value={tab}
          onChange={(t) => {
            setTab(t);
            if (t === "forecast") setForecastOpened(true);
          }}
          options={[
            { value: "severity", label: "How severe would a collision be?" },
            { value: "forecast", label: "Which hotspots next (2026-2028)?" },
          ]}
        />
      </div>
      {/* both stay mounted so each keeps its state when switching */}
      <div className={tab === "severity" ? "" : "hidden"}>
        <SeverityTab />
      </div>
      <div className={tab === "forecast" ? "" : "hidden"}>{forecastOpened && <ForecastTab />}</div>
    </>
  );
}

// ====================================================================== severity scenarios
/** Real collisions of the test years that look like a scenario, next to the model's calibrated chances. */
type Check = {
  predicted: { ksi: number | null; fatal: number | null };
  actual: { n: number; ksi: number | null; fatal: number | null; n_ksi: number; n_fatal: number };
  matched_on: string[];
  dropped: string[];
  years: string;
};

function usePrediction<T = Score>(s: Scenario, path = "/api/predict") {
  const body = JSON.stringify(s);
  const [res, setRes] = useState<{ body: string; score?: T; error?: string }>({ body: "" });
  useEffect(() => {
    const ctrl = new AbortController();
    const t = setTimeout(() => {
      postJSON<T>(path, JSON.parse(body), ctrl.signal)
        .then((score) => setRes({ body, score }))
        .catch((e: Error) => !ctrl.signal.aborted && setRes((r) => ({ body, score: r.score, error: e.message })));
    }, 200); // wait for the user to stop moving a slider
    return () => {
      clearTimeout(t);
      ctrl.abort();
    };
  }, [body, path]);
  return { score: res.score, error: res.body === body ? res.error : undefined, loading: res.body !== body };
}

function SeverityTab() {
  const { meta } = useMeta();
  const model = useApi<ModelInfo>("/api/model");
  const [scen, setScen] = useState(DEFAULTS);
  const [target, setTarget] = useState<Key>("A");
  const [places, setPlaces] = useState<Partial<Record<Key, Area>>>({});
  const [placing, setPlacing] = useState(false);
  const [placeError, setPlaceError] = useState<string>();

  const a = usePrediction(scen.A);
  const b = usePrediction(scen.B);
  const checkA = usePrediction<Check>(scen.A, "/api/predict/check");
  const checkB = usePrediction<Check>(scen.B, "/api/predict/check");
  const set = (k: Key) => (patch: Partial<Scenario>) => setScen((s) => ({ ...s, [k]: { ...s[k], ...patch } }));

  async function place(lat: number, lon: number) {
    setPlacing(true);
    setPlaceError(undefined);
    try {
      const area = await getJSON<Area>(apiPath("/area", { lat, lon, radius: LOCAL_RADIUS_M }));
      setPlaces((p) => ({ ...p, [target]: area }));
      set(target)(area.suggest);
    } catch (e) {
      setPlaceError((e as Error).message);
    } finally {
      setPlacing(false);
    }
  }

  const circles = useMemo<MapCircle[]>(
    () =>
      (Object.entries(places) as [Key, Area][]).map(([k, p]) => ({
        id: k,
        lat: p.lat,
        lon: p.lon,
        radius: LOCAL_RADIUS_M,
        meters: true,
        color: SCENARIO_COLOR[k],
        fillOpacity: 0.1,
        letter: k,
        tooltip: `Scenario ${k}`,
      })),
    [places],
  );
  const frameKey = circles.map((c) => `${c.id}${c.lat}${c.lon}`).join("|");
  const ref = model.data?.reference;

  if (model.error) return <ErrorBox error={model.error} />;
  return (
    <div className="space-y-4">
      <Caption>
        Describe two collisions and compare them. The gradient-boosting model (trained on 2015-2022, tested on 2023-2025)
        only uses what is known at the scene. The result is the <b>calibrated probability</b> that such a collision is
        serious or fatal, and how the scenario ranks among real collisions of the test years.
      </Caption>

      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-800">Place the scenarios on the map (optional)</h2>
          <div className="flex items-center gap-2 text-xs text-slate-600">
            A click places
            <Segmented value={target} onChange={setTarget} options={[{ value: "A", label: "Scenario A" }, { value: "B", label: "Scenario B" }]} />
            {placing && <Spinner label="" />}
          </div>
        </div>
        <div className="h-[340px] overflow-hidden rounded-lg border border-slate-200">
          <PointsMap circles={circles} frameKey={frameKey} onClick={place} maxZoom={14} />
        </div>
        <ErrorBox error={placeError} />
        <Caption>
          Click a place: the scenario takes the speed limit, road type, area and junction most often recorded within{" "}
          {LOCAL_RADIUS_M} m there, and shows what really happened at that place.
        </Caption>
        <div className="mt-3 grid gap-3 md:grid-cols-2">
          {(["A", "B"] as Key[]).map((k) => (
            <PlaceNote key={k} k={k} p={places[k]} score={(k === "A" ? a : b).score} gbKsi={ref?.actual_ksi_rate} years={ref?.years} />
          ))}
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        {(["A", "B"] as Key[]).map((k) => (
          <ScenarioForm key={k} k={k} s={scen[k]} onChange={set(k)} meta={meta} />
        ))}
      </div>

      <Card title="Result">
        <ErrorBox error={a.error ?? b.error} />
        {!a.score || !b.score || !ref ? (
          <Spinner />
        ) : (
          <>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              {(["A", "B"] as Key[]).map((k) => {
                const sc = (k === "A" ? a.score : b.score)!;
                return sc.ksi_prob !== undefined ? (
                  <Metric key={k} label={`${k} · chance serious or fatal`} value={pct(sc.ksi_prob)} accent={SCENARIO_COLOR[k]}
                    hint={`Calibrated probability. All of GB in ${ref.years}: ${pct(ref.actual_ksi_rate)}.`} />
                ) : (
                  <Metric key={k} label={`${k} · serious-or-fatal risk`} value={`riskier than ${sc.ksi_pct.toFixed(0)}%`}
                    accent={SCENARIO_COLOR[k]} hint={`Riskier than ${sc.ksi_pct.toFixed(0)}% of the real collisions of ${ref.years}.`} />
                );
              })}
              {(["A", "B"] as Key[]).map((k) => {
                const sc = (k === "A" ? a.score : b.score)!;
                return sc.fatal_prob !== undefined ? (
                  <Metric key={k} label={`${k} · chance fatal`} value={pct(sc.fatal_prob)} accent={SCENARIO_COLOR[k]}
                    hint={`${sc.fatal_ratio.toFixed(1)}× the typical collision. All of GB: about 1.5%.`} />
                ) : (
                  <Metric key={k} label={`${k} · fatal risk`} value={`${sc.fatal_ratio.toFixed(1)}× typical`} accent={SCENARIO_COLOR[k]}
                    hint="Fatal score divided by the score of the median real collision." />
                );
              })}
            </div>
            <div className="mt-4 space-y-3">
              {([["Serious or fatal", "ksi_pct"], ["Fatal", "fatal_pct"]] as const).map(([name, f]) => (
                <div key={f}>
                  <div className="mb-1 text-xs font-medium text-slate-600">{name}: percentile among real {ref.years} collisions</div>
                  {(["A", "B"] as Key[]).map((k) => {
                    const v = (k === "A" ? a.score! : b.score!)[f];
                    return (
                      <div key={k} className="mb-1 flex items-center gap-2">
                        <span className="w-4 text-xs font-semibold" style={{ color: SCENARIO_COLOR[k] }}>{k}</span>
                        <div className="h-4 flex-1 rounded bg-slate-100">
                          <div className="h-4 rounded transition-all" style={{ width: `${v}%`, background: SCENARIO_COLOR[k] }} />
                        </div>
                        <span className="w-10 text-right text-xs tabular-nums text-slate-600">{v.toFixed(0)}</span>
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
            <Caption>
              B is{" "}
              {(b.score.fatal_prob !== undefined && a.score.fatal_prob
                ? b.score.fatal_prob / a.score.fatal_prob
                : b.score.fatal_ratio / a.score.fatal_ratio
              ).toFixed(1)}
              × as likely as A to be fatal, if a collision happens. Probabilities come from a calibrated copy of the
              model (trained 2015-2021, calibrated on 2022, checked on 2023-2025); they describe a collision of this
              kind, not the chance that one happens. {(a.loading || b.loading) && "Updating…"}
            </Caption>
          </>
        )}
      </Card>

      <RealityCheck checks={{ A: checkA.score, B: checkB.score }} loading={checkA.loading || checkB.loading} error={checkA.error ?? checkB.error} />

      {model.data && <ModelExplainer info={model.data} />}
    </div>
  );
}

/** The model's answer next to what happened in real collisions of the same kind, years it never saw. */
const share = (p: number | null) => (p === null ? "–" : `${(100 * p).toFixed(1)}%`);

function RealityCheck({ checks, loading, error }: { checks: Partial<Record<Key, Check>>; loading: boolean; error?: string }) {
  const years = checks.A?.years ?? checks.B?.years ?? "2023-2025";
  return (
    <Card title={`Prediction vs reality: real collisions like these in ${years}`}>
      <ErrorBox error={error} />
      {!checks.A || !checks.B ? (
        <Spinner />
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-2 py-2 font-medium" />
                  <th className="px-2 py-2 font-medium">Similar real collisions</th>
                  <th className="px-2 py-2 font-medium">Serious or fatal: model</th>
                  <th className="px-2 py-2 font-medium">Serious or fatal: real</th>
                  <th className="px-2 py-2 font-medium">Fatal: model</th>
                  <th className="px-2 py-2 font-medium">Fatal: real</th>
                </tr>
              </thead>
              <tbody>
                {(["A", "B"] as Key[]).map((k) => {
                  const c = checks[k]!;
                  return (
                    <tr key={k} className="border-b border-slate-100">
                      <td className="px-2 py-2 font-semibold" style={{ color: SCENARIO_COLOR[k] }}>{k}</td>
                      <td className="px-2 py-2 tabular-nums">{fmt(c.actual.n)}</td>
                      <td className="px-2 py-2 tabular-nums">{share(c.predicted.ksi)}</td>
                      <td className="px-2 py-2 tabular-nums font-semibold">
                        {share(c.actual.ksi)} <span className="font-normal text-slate-500">({fmt(c.actual.n_ksi)})</span>
                      </td>
                      <td className="px-2 py-2 tabular-nums">{share(c.predicted.fatal)}</td>
                      <td className="px-2 py-2 tabular-nums font-semibold">
                        {share(c.actual.fatal)} <span className="font-normal text-slate-500">({fmt(c.actual.n_fatal)})</span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {(["A", "B"] as Key[]).map((k) =>
            checks[k]!.dropped.length ? (
              <Caption key={k}>
                {k}: too few collisions matched every condition, so {checks[k]!.dropped.join(", ")}{" "}
                {checks[k]!.dropped.length > 1 ? "were" : "was"} left out.
              </Caption>
            ) : null,
          )}
          <Note>
            <b>How to read it.</b> &quot;Similar&quot; means real collisions of {years} with the same{" "}
            {checks.A.matched_on.join(", ")}. Those years were never used to train the model, so this is a fair check.
            The model also uses details these collisions do not all share (hour, weather, number of vehicles, driver
            age…), so a gap of a few points is expected; the real share tells you what usually happens on that kind of
            road, the model what it expects for your exact scene. With few collisions (a few hundred) the real share is
            itself uncertain by several points. {loading && "Updating…"}
          </Note>
        </>
      )}
    </Card>
  );
}

/** One scenario's place, one fact per line: where, what really happened there, and the model's answer. */
function PlaceNote({ k, p, score, gbKsi, years }: { k: Key; p?: Area; score?: Score; gbKsi?: number; years?: string }) {
  const rows: [string, React.ReactNode][] = [];
  if (p) {
    rows.push(["Latitude", p.lat.toFixed(5)], ["Longitude", p.lon.toFixed(5)]);
    rows.push([
      `Between 2015 and 2025, within ${LOCAL_RADIUS_M} m`,
      p.n ? (
        <>
          {fmt(p.n)} collisions, <b>{Math.round(100 * (p.ksi_share ?? 0))}%</b> serious or fatal ({p.fatal} fatal)
        </>
      ) : (
        "no recorded collision: road fields unchanged"
      ),
    ]);
  } else {
    rows.push(["Place", "not placed: the form values are used as they are"]);
  }
  rows.push([`All of GB in ${years ?? "…"}`, gbKsi !== undefined ? `${Math.round(100 * gbKsi)}% serious or fatal` : "…"]);
  rows.push([
    "Prediction",
    score ? (
      <>
        {score.ksi_prob !== undefined && score.fatal_prob !== undefined ? (
          <>
            <b>{pct(score.ksi_prob)}</b> chance serious or fatal · <b>{pct(score.fatal_prob)}</b> fatal (riskier than{" "}
            {score.ksi_pct.toFixed(0)}% of real collisions)
          </>
        ) : (
          <>
            riskier than <b>{score.ksi_pct.toFixed(0)}%</b> of real collisions · fatal risk{" "}
            <b>{score.fatal_ratio.toFixed(1)}×</b> typical
          </>
        )}
      </>
    ) : (
      "…"
    ),
  ]);
  return (
    <div className="rounded-lg border-l-4 bg-slate-50 px-3 py-2" style={{ borderColor: SCENARIO_COLOR[k] }}>
      <div className="mb-1 text-sm font-semibold" style={{ color: SCENARIO_COLOR[k] }}>Scenario {k}</div>
      <dl className="space-y-0.5 text-sm">
        {rows.map(([name, value]) => (
          <div key={name} className="flex flex-wrap gap-x-2">
            <dt className="text-slate-500">{name}:</dt>
            <dd className="text-slate-800">{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function ScenarioForm({
  k,
  s,
  onChange,
  meta,
}: {
  k: Key;
  s: Scenario;
  onChange: (p: Partial<Scenario>) => void;
  meta: ReturnType<typeof useMeta>["meta"];
}) {
  const L = meta?.labels;
  const opts = (t?: Record<string, string>) => Object.entries(t ?? {}).map(([v, l]) => ({ value: Number(v), label: l }));
  const slider = (name: string, key: "hour" | "month" | "driver_age", min: number, max: number, show = (v: number) => String(v)) => (
    <Field label={`${name}: ${show(s[key])}`}>
      <input type="range" min={min} max={max} value={s[key]} onChange={(e) => onChange({ [key]: Number(e.target.value) })} className="w-full accent-slate-800" />
    </Field>
  );
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return (
    <section className="rounded-xl border-2 bg-white p-4 shadow-sm" style={{ borderColor: SCENARIO_COLOR[k] }}>
      <h2 className="mb-3 text-sm font-semibold" style={{ color: SCENARIO_COLOR[k] }}>Scenario {k}</h2>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Speed limit (mph)">
          <Select value={s.speed_limit} onChange={(v) => onChange({ speed_limit: v })} options={(meta?.speed_limits ?? [20, 30, 40, 50, 60, 70]).map((v) => ({ value: v, label: String(v) }))} />
        </Field>
        <Field label="Area">
          <Select value={s.urban_or_rural_area} onChange={(v) => onChange({ urban_or_rural_area: v })} options={opts(L?.urban_rural)} />
        </Field>
        <Field label="Road type">
          <Select value={s.road_type} onChange={(v) => onChange({ road_type: v })} options={opts(L?.road_type)} />
        </Field>
        <Field label="Junction">
          <Select
            value={s.junction_detail ?? -1}
            onChange={(v) => onChange({ junction_detail: v === -1 ? null : v })}
            options={[...opts(L?.junction), { value: -1, label: "Unknown" }]}
          />
        </Field>
        <Field label="Light">
          <Select value={s.light_conditions} onChange={(v) => onChange({ light_conditions: v })} options={opts(L?.light)} />
        </Field>
        <Field label="Weather">
          <Select value={s.weather_conditions} onChange={(v) => onChange({ weather_conditions: v })} options={opts(L?.weather)} />
        </Field>
        <Field label="Road surface">
          <Select value={s.road_surface_conditions} onChange={(v) => onChange({ road_surface_conditions: v })} options={opts(L?.surface)} />
        </Field>
        <Field label="Vehicles involved">
          <Select value={s.number_of_vehicles} onChange={(v) => onChange({ number_of_vehicles: v })} options={Array.from({ length: 10 }, (_, i) => ({ value: i + 1, label: String(i + 1) }))} />
        </Field>
        <Field label="Day">
          <Select value={s.day_of_week} onChange={(v) => onChange({ day_of_week: v })} options={[2, 3, 4, 5, 6, 7, 1].map((d) => ({ value: d, label: L?.day_of_week[String(d)] ?? String(d) }))} />
        </Field>
        {slider("Hour", "hour", 0, 23, (v) => `${v}:00`)}
        {slider("Month", "month", 1, 12, (v) => MONTHS[v - 1])}
        {slider("Youngest driver's age", "driver_age", 17, 90)}
      </div>
      <div className="mt-3">
        <span className="mb-1 block text-xs font-medium text-slate-600">Involved</span>
        <div className="flex flex-wrap gap-x-4 gap-y-1">
          {(["motorcycle", "bicycle", "hgv", "bus", "pedestrian"] as const).map((f) => (
            <Toggle key={f} checked={s[f]} onChange={(v) => onChange({ [f]: v })} label={f === "hgv" ? "HGV" : f[0].toUpperCase() + f.slice(1)} />
          ))}
        </div>
      </div>
    </section>
  );
}

function ModelExplainer({ info }: { info: ModelInfo }) {
  const { reference: ref, test_results: t } = info;
  const imp = Object.entries(info.top_features).map(([name, v]) => ({ name: name.replace(/_/g, " "), v }));
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="How to read this, and what the model can and cannot do">
        <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-700">
          <li>
            <b>Relative, not a probability.</b> The model was trained with class weights so that it does not ignore the
            rare fatal cases, so its raw scores are inflated. We show where a scenario ranks among the {fmt(ref.n)} real
            collisions of {ref.years} instead. &ldquo;Typical&rdquo; = the median collision.
          </li>
          <li><b>It assumes a collision happens.</b> It does not say how likely a crash is, only how severe it would be.</li>
          <li>
            <b>The place itself is not an input.</b> Clicking the map only fills in the road fields from the collisions
            recorded there.
          </li>
          <li>
            <b>Test results ({ref.years}, never seen in training):</b> finds {Math.round(100 * (t.recall_fatal ?? 0))}% of
            fatal collisions, AUC {(t.AUC_fatal ?? 0).toFixed(2)} for fatal vs the rest, but only{" "}
            {(100 * (t.precision_fatal ?? 0)).toFixed(1)}% of the collisions it flags as fatal are fatal. It ranks risk; it
            cannot predict a single collision. Accuracy is not shown on purpose: always answering &ldquo;slight&rdquo;
            would score {Math.round(100 * (1 - ref.actual_ksi_rate))}%.
          </li>
          <li><b>Scene-only inputs.</b> Casualty outcomes are never used (they would give the answer away).</li>
        </ul>
      </Card>
      <Card title="What drives the model overall">
        <ResponsiveContainer width="100%" height={Math.max(200, 26 * imp.length)}>
          <BarChart data={imp} layout="vertical" margin={{ left: 10, right: 10 }}>
            <CartesianGrid horizontal={false} stroke="#e2e8f0" />
            <XAxis type="number" tick={{ fontSize: 11, fill: "#64748b" }} tickLine={false} />
            <YAxis type="category" dataKey="name" tick={{ fontSize: 11, fill: "#64748b" }} width={130} tickLine={false} axisLine={false} />
            <Tooltip formatter={(v) => Number(v).toFixed(4)} cursor={{ fill: "#f1f5f9" }} />
            <Bar dataKey="v" name="Importance" fill="#e15759" radius={[0, 3, 3, 0]} />
          </BarChart>
        </ResponsiveContainer>
        <Caption>Drop in balanced accuracy when the input is shuffled (permutation importance, test years).</Caption>
      </Card>
    </div>
  );
}

// ====================================================================== hotspot forecast
type ForecastRow = {
  rank: number;
  forecast_rank: number;
  cluster_id: number;
  district_name: string;
  risk_level: RiskLevel;
  forecast_score_per_year: number;
  n_accidents: number;
  n_fatal: number;
  n_serious: number;
  lat: number;
  lon: number;
};
type Forecast = {
  metrics: {
    ranking: Record<string, { spearman: number }>;
    mae: { model?: number; same_as_past?: number; always_the_average?: number };
    forecast_hotspots: number | null;
    matched_hotspots: number | null;
  };
  counts: { hotspots: number; critical: number; with_forecast: number; critical_with_forecast: number };
  hotspots: ForecastRow[];
};

type SortKey = "rank" | "cluster_id" | "district_name" | "risk_level" | "forecast_score_per_year" | "n_accidents" | "n_fatal" | "n_serious";
/** Most severe first when sorting by risk level ascending. */
const RISK_ORDER: Record<RiskLevel, number> = { Critical: 0, High: 1, Medium: 2, Low: 3 };

function ForecastTab() {
  const [n, setN] = useState(50);
  const [withPast, setWithPast] = useState(false);
  const { data, error, loading } = useApi<Forecast>(apiPath("/forecast", { n }));
  const rows = useMemo(() => data?.hotspots ?? [], [data]);
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: "rank", desc: false });
  const columns: { key: SortKey; label: string; desc: boolean; title?: string }[] = [
    { key: "rank", label: "Rank", desc: false },
    { key: "cluster_id", label: "Hotspot", desc: false },
    { key: "district_name", label: "District", desc: false },
    { key: "risk_level", label: "Risk level (past)", desc: false },
    { key: "forecast_score_per_year", label: "Expected harm / year", desc: true,
      title: "Severity-weighted collisions per year expected in 2026-2028: fatal 10, serious 3, slight 1" },
    ...(withPast
      ? ([
          { key: "n_accidents", label: "Collisions 2015-25", desc: true },
          { key: "n_fatal", label: "Fatal", desc: true },
          { key: "n_serious", label: "Serious", desc: true },
        ] as const)
      : []),
  ];
  const sorted = useMemo(() => {
    const value = (r: ForecastRow) => (sort.key === "risk_level" ? RISK_ORDER[r.risk_level] : r[sort.key]);
    return [...rows].sort((x, y) => {
      const a = value(x);
      const b = value(y);
      const c = typeof a === "string" ? a.localeCompare(b as string) : (a as number) - (b as number);
      return (sort.desc ? -c : c) || x.rank - y.rank;
    });
  }, [rows, sort]);
  const circles = useMemo<MapCircle[]>(() => {
    const biggest = Math.max(1, ...rows.map((r) => r.forecast_score_per_year));
    return rows.map((r) => ({
      id: String(r.cluster_id),
      lat: r.lat,
      lon: r.lon,
      radius: 4 + 10 * Math.sqrt(r.forecast_score_per_year / biggest),
      color: RISK_COLOR[r.risk_level] ?? "#a0a0a0",
      tooltip:
        `<b>#${r.rank} · hotspot ${r.cluster_id}</b> · ${r.district_name}<br>` +
        `Expected harm: ${r.forecast_score_per_year.toFixed(1)} points / year (fatal 10, serious 3, slight 1)<br>` +
        `Past: ${r.n_accidents} collisions, ${r.n_fatal} fatal, ${r.n_serious} serious (${r.risk_level})`,
    }));
  }, [rows]);

  if (error) return <ErrorBox error={error} />;
  if (!data) return <Spinner />;
  const rk = data.metrics.ranking;
  const mae = data.metrics.mae;
  return (
    <div className="space-y-4">
      <Caption>
        For each hotspot active in 2021-2025, a gradient-boosting model forecasts the severity-weighted collisions per year
        in 2026-2028 (fatal = 10, serious = 3, slight = 1). Trained on 2015-2019 → 2020-2022 and tested on 2018-2022 →
        2023-2025.
      </Caption>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Metric label="Ranking quality: model" value={rk["Model (gradient boosting)"]?.spearman.toFixed(2) ?? "–"} hint="Spearman correlation on the test years." />
        <Metric label="Ranking: past collision count" value={rk["Baseline: past collision count"]?.spearman.toFixed(2) ?? "–"} />
        <Metric label="Level error: model" value={mae.model?.toFixed(2) ?? "–"} hint="Mean absolute error, score per year." />
        <Metric label="Level error: 'same as the past'" value={mae.same_as_past?.toFixed(2) ?? "–"} />
      </div>
      <Note tone="finding">
        <b>Finding:</b> to rank hotspots, the model does no better than simply counting past collisions. Hotspots are
        persistent places, and road or vehicle details add little beyond their history. The model is better at the
        expected level of harm.
      </Note>

      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-sm font-semibold text-slate-800">Top {n} hotspots by forecast</h2>
          <div className="flex items-center gap-3">
            <input type="range" min={10} max={200} step={10} value={n} onChange={(e) => setN(Number(e.target.value))} className="w-48 accent-slate-800" />
            {loading && <Spinner label="" />}
            <Toggle checked={withPast} onChange={setWithPast} label="Show past figures" />
          </div>
        </div>
        <div className="h-[460px] overflow-hidden rounded-lg border border-slate-200">
          <PointsMap circles={circles} frameKey={String(n)} maxZoom={12} />
        </div>
        <Caption>
          Marker size = expected harm in 2026-2028; colour = past risk level (dark red = Critical). Hover a marker for
          its numbers.
        </Caption>
        <Note>
          <b>Expected harm / year</b> = the severity-weighted collisions the model expects each year in 2026-2028,
          counting a fatal collision as 10 points, a serious one as 3 and a slight one as 1. For example 15 points could
          be one fatal and five slight collisions a year, or five serious ones.
        </Note>
        <div className="mt-3 max-h-[420px] overflow-auto">
          <table className="w-full text-left text-sm">
            <thead className="sticky top-0 border-b border-slate-200 bg-white text-xs uppercase text-slate-500">
              <tr>
                {columns.map((c) => (
                  <th key={c.key} className="px-2 py-2 font-medium">
                    <button
                      type="button"
                      onClick={() => setSort((s) => ({ key: c.key, desc: s.key === c.key ? !s.desc : c.desc }))}
                      className="inline-flex items-center gap-1 uppercase hover:text-slate-900"
                      title={c.title}
                    >
                      {c.label}
                      <span className="text-slate-400">{sort.key === c.key ? (sort.desc ? "▼" : "▲") : "↕"}</span>
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {sorted.map((r) => (
                <tr key={r.cluster_id} className="border-b border-slate-100">
                  <td className="px-2 py-1.5 tabular-nums">{r.rank}</td>
                  <td className="px-2 py-1.5 tabular-nums">{r.cluster_id}</td>
                  <td className="px-2 py-1.5">{r.district_name}</td>
                  <td className="px-2 py-1.5">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2.5 w-2.5 rounded-full" style={{ background: RISK_COLOR[r.risk_level] }} />
                      {r.risk_level}
                    </span>
                  </td>
                  <td className="px-2 py-1.5 tabular-nums">{r.forecast_score_per_year.toFixed(2)}</td>
                  {withPast && (
                    <>
                      <td className="px-2 py-1.5 tabular-nums">{r.n_accidents}</td>
                      <td className="px-2 py-1.5 tabular-nums">{r.n_fatal}</td>
                      <td className="px-2 py-1.5 tabular-nums">{r.n_serious}</td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <Caption>
          Ranks count the {fmt(data.counts.with_forecast)} hotspots of the map that have a forecast (
          {fmt(data.counts.critical_with_forecast)} of the {fmt(data.counts.critical)} Critical ones). The model forecast{" "}
          {data.metrics.forecast_hotspots ? fmt(data.metrics.forecast_hotspots) : "more"} places active in 2021-2025;
          the others match no hotspot of the map. Hotspots inactive since 2021 have no forecast. Click a column title to
          sort.
        </Caption>
      </Card>
    </div>
  );
}
