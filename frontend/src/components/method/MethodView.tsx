"use client";

import Link from "next/link";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card, Caption, ErrorBox, Metric, Note, PageHeader, Spinner } from "@/components/ui";
import { useApi } from "@/lib/api";

type Measures = Record<string, number>;
type Ranking = {
  train_years: string;
  test_years: string;
  hotspots_ranked: number;
  relevant_hotspots: number;
  relevance: string;
  k: number[];
  results: Record<string, Measures>;
};
type Bin = { predicted: number; observed: number; n: number };
type CalTarget = {
  name: string;
  actual_rate: number;
  mean_raw_score: number;
  mean_calibrated: number;
  brier_raw: number;
  brier_calibrated: number;
  brier_constant: number;
  ece_raw: number;
  ece_calibrated: number;
  auc: number;
  reliability: Bin[];
};
type Calibration = {
  train_years: string;
  calibration_year: number;
  test_years: string;
  targets: Record<"ksi" | "fatal", CalTarget>;
  per_year: { year: number; actual_ksi: number; predicted_ksi: number; actual_fatal: number; predicted_fatal: number }[];
};
type Results = {
  clustering_stability: Record<string, number>;
  severity_model: { test_results?: Record<string, Measures> };
  hotspot_forecast: {
    ranking_metrics?: Record<string, Measures>;
    mae?: Record<string, number>;
    backtest?: Backtest;
  };
  ranking_evaluation: Partial<Ranking>;
  severity_calibration: Partial<Calibration>;
  model_reference: { years: string; n: number; actual_ksi_rate: number } | null;
};

type Backtest = {
  years: { history: string; outcome: string };
  bins: { predicted: number; actual: number; past: number; n: number }[];
  points: { predicted: number; actual: number; past: number }[];
  share_close: { model: number; same_as_past: number };
  close_rule: string;
};

const p0 = (x: number) => `${(100 * x).toFixed(0)}%`;
const p1 = (x: number) => `${(100 * x).toFixed(1)}%`;
const n3 = (x: number) => x.toFixed(3);

const STEPS: [string, string][] = [
  ["Ingest", "STATS19 CSV, 3 tables, 1979-2025 → Parquet (PySpark)"],
  ["Clean", "types, bad coordinates, unknown codes → NULL"],
  ["Features", "3 tables aggregated to one row per collision, 2015+"],
  ["Hotspots", "HDBSCAN per district on 100 m grid cells (metres)"],
  ["Risk score", "severity-weighted rate → percentile → risk level"],
  ["Models", "severity classifier (calibrated), 3-year hotspot forecast"],
  ["PostGIS", "1.25 M collisions, 10,915 hotspots, spatial indexes"],
  ["API + web", "FastAPI + Next.js: map, search, statistics, prediction"],
];

export function MethodView() {
  const { data, error } = useApi<Results>("/api/results");
  return (
    <div className="space-y-5">
      <PageHeader title="Method & limits">
        How the system is built, how each part was validated on years it had never seen, and what it cannot say.
      </PageHeader>
      <ErrorBox error={error} />
      <Pipeline />
      {!data ? (
        !error && <Spinner />
      ) : (
        <>
          <RetrievalCard r={data.ranking_evaluation} />
          <HotspotCard s={data.clustering_stability} />
          <SeverityCard tests={data.severity_model.test_results} cal={data.severity_calibration} />
          <ForecastCard f={data.hotspot_forecast} />
        </>
      )}
      <LimitsCard />
      <DataCard />
    </div>
  );
}

function Pipeline() {
  return (
    <Card title="Pipeline">
      <ol className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {STEPS.map(([name, what], i) => (
          <li key={name} className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
            <div className="text-xs font-semibold text-slate-500">
              {i + 1}. <span className="text-slate-900">{name}</span>
            </div>
            <div className="mt-0.5 text-xs text-slate-600">{what}</div>
          </li>
        ))}
      </ol>
      <Caption>
        Each stage reads the previous stage&apos;s file and ends with sanity checks that stop the pipeline rather than
        pass wrong data on. Everything is evaluated with a time split: fitted on 2015-2022, judged on 2023-2025.
      </Caption>
    </Card>
  );
}

function Table({ head, rows, highlight }: { head: string[]; rows: (string | number)[][]; highlight?: number }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[520px] text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-left text-xs text-slate-500">
            {head.map((h, i) => (
              <th key={h} className={`py-1.5 pr-3 font-medium ${i ? "text-right" : ""}`}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, j) => (
            <tr key={j} className={`border-b border-slate-100 ${j === highlight ? "bg-sky-50 font-medium" : ""}`}>
              {r.map((c, i) => (
                <td key={i} className={`py-1.5 pr-3 ${i ? "text-right tabular-nums" : ""}`}>{c}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RetrievalCard({ r }: { r: Partial<Ranking> }) {
  const names = Object.keys(r.results ?? {});
  const ours = names.find((n) => n.startsWith("Severity-weighted"));
  const count = names.find((n) => n.startsWith("Collision count"));
  const ks = r.k ?? [];
  return (
    <Card title="Information retrieval: search and ranking">
      <div className="space-y-2 text-sm text-slate-700">
        <p>
          The system answers two retrieval queries. <b>Search</b> (<Link className="text-sky-700 underline" href="/search">Search page</Link>):
          &quot;collisions within <i>R</i> metres of this point&quot;, a PostGIS <code>ST_DWithin</code> query on a GiST
          spatial index, ranked by severity then distance. <b>Hotspot ranking</b> (the map): &quot;where will collisions
          do the most harm next?&quot;, each hotspot being a document ranked by its risk score.
        </p>
        <p>
          The ranking is scored like a search engine. Hotspots were re-found using {r.train_years ?? "2015-2022"} only,
          ranked with what was known then, and judged on what happened in {r.test_years ?? "2023-2025"}. A hotspot is
          relevant if its later harm per year is in the top 5% ({r.relevant_hotspots ?? "…"} of{" "}
          {r.hotspots_ranked?.toLocaleString("en-GB") ?? "…"}).
        </p>
      </div>
      {r.results && ours ? (
        <>
          <div className="mt-3">
            <Table
              head={["Ranker", ...ks.map((k) => `P@${k}`), ...ks.map((k) => `nDCG@${k}`)]}
              rows={names.map((n) => [n, ...ks.map((k) => n3(r.results![n][`precision@${k}`])), ...ks.map((k) => n3(r.results![n][`nDCG@${k}`]))])}
              highlight={names.indexOf(ours)}
            />
          </div>
          <div className="mt-3 grid gap-2 md:grid-cols-2">
            <Note tone="finding">
              Of the 100 hotspots ranked highest, <b>{p0(r.results[ours]["precision@100"])}</b> are among the most harmful
              places three years later, against {p0(r.results["Random order (floor)"]?.["precision@100"] ?? 0.05)} for a random
              order.
            </Note>
            {count && (
              <Note tone="info">
                Ranking by plain collision count does as well or slightly better (nDCG@10 {n3(r.results[count]["nDCG@10"])} vs{" "}
                {n3(r.results[ours]["nDCG@10"])}): fatal collisions are rare and scattered, so weighting by severity adds noise
                to the order while making the score reflect harm.
              </Note>
            )}
          </div>
          <Caption>
            P@k = share of the top k that are relevant. nDCG@k uses the later harm itself as graded relevance (1 = perfect
            order). Random order is averaged over 200 shuffles. Source: pipeline/08_ranking_eval.py.
          </Caption>
        </>
      ) : (
        <Note tone="warn">Run pipeline/08_ranking_eval.py to produce the ranking evaluation.</Note>
      )}
    </Card>
  );
}

function HotspotCard({ s }: { s: Record<string, number> }) {
  if (!s || !Object.keys(s).length) return null;
  return (
    <Card title="Are the hotspots real places? (out-of-time check)">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Metric label="Lift of the top 100" value={`${s["top100_test_rate_vs_average_hotspot (lift)"].toFixed(1)}×`}
          hint="Later collision rate of the top 100 vs the average hotspot." />
        <Metric label="Persistence" value={p0(s["top100_test_rate_vs_own_train_rate (persistence)"])}
          hint="Top-100 later rate as a share of their own earlier rate." />
        <Metric label="Later collisions inside" value={`${s["share_of_test_collisions_inside_those_hotspots_%"]}%`}
          hint="Share of 2023-2025 collisions falling in hotspots found on 2015-2022." />
        <Metric label="Hotspots gone quiet" value={`${s["hotspots_with_zero_test_collisions_%"]}%`}
          hint="Hotspots with no collision at all in the test years." />
      </div>
      <Caption>
        Hotspots found on 2015-2022 keep {s["share_of_test_collisions_inside_those_hotspots_%"]}% of later collisions
        (vs {s["share_of_training_collisions_in_hotspots_%"]}% before), and the busiest keep {p0(s["top100_test_rate_vs_own_train_rate (persistence)"])} of
        their rate while collisions nationally fell to {p0(s["counts_only: national_trend (all collisions)"])}. Clustering: HDBSCAN per
        district on British National Grid metres, clusters wider than ~500 m split.
      </Caption>
    </Card>
  );
}

function ReliabilityChart({ t }: { t: CalTarget }) {
  const data = t.reliability.map((b) => ({ x: 100 * b.predicted, observed: 100 * b.observed, perfect: 100 * b.predicted }));
  const axis = { fontSize: 11, fill: "#64748b" };
  return (
    <div>
      <div className="mb-1 text-xs font-medium text-slate-600">{t.name}: predicted vs observed (10 equal bins)</div>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={data} margin={{ top: 5, right: 10, left: -15, bottom: 0 }}>
          <CartesianGrid stroke="#e2e8f0" />
          <XAxis dataKey="x" type="number" tick={axis} unit="%" domain={[0, "auto"]} tickFormatter={(v) => Number(v).toFixed(0)} />
          <YAxis tick={axis} unit="%" />
          <Tooltip formatter={(v) => `${Number(v).toFixed(2)}%`} labelFormatter={(v) => `predicted ${Number(v).toFixed(2)}%`} />
          <Legend wrapperStyle={{ fontSize: 12 }} />
          <Line dataKey="perfect" name="perfect calibration" stroke="#94a3b8" strokeDasharray="4 4" dot={false} />
          <Line dataKey="observed" name="observed 2023-2025" stroke="#e15759" />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function SeverityCard({ tests, cal }: { tests?: Record<string, Measures>; cal: Partial<Calibration> }) {
  const names = Object.keys(tests ?? {});
  return (
    <Card title="Severity model">
      {tests && (
        <>
          <Table
            head={["Model (test 2023-2025)", "macro-F1", "Fatal recall", "Fatal precision", "AUC fatal", "AUC serious+fatal"]}
            rows={names.map((n) => [n, n3(tests[n].macro_F1), p0(tests[n].recall_fatal), p1(tests[n].precision_fatal), n3(tests[n].AUC_fatal), n3(tests[n].AUC_serious_or_fatal)])}
            highlight={names.indexOf("Gradient boosting")}
          />
          <Caption>
            23 scene-only features (no casualty columns: severity is defined by the worst casualty). No accuracy is shown on
            purpose: always answering &quot;slight&quot; would score 79%. The model ranks risk; only about 1 in 20 collisions it
            flags as fatal really is.
          </Caption>
        </>
      )}
      {cal.targets ? (
        <div className="mt-4 border-t border-slate-100 pt-4">
          <div className="mb-2 text-sm font-semibold text-slate-800">Calibration: from scores to probabilities</div>
          <p className="mb-3 text-sm text-slate-700">
            The classifier is trained with class weights, which inflates its scores (mean &quot;fatal&quot; score{" "}
            {p1(cal.targets.fatal.mean_raw_score)} for a real rate of {p1(cal.targets.fatal.actual_rate)}). A copy trained on{" "}
            {cal.train_years} is calibrated on {cal.calibration_year} (Platt scaling) and checked on {cal.test_years}.
          </p>
          <Table
            head={["Target", "Real rate", "Mean predicted", "Brier raw", "Brier calibrated", "Base-rate Brier", "ECE raw", "ECE calibrated"]}
            rows={(["ksi", "fatal"] as const).map((k) => {
              const t = cal.targets![k];
              return [t.name, p1(t.actual_rate), p1(t.mean_calibrated), n3(t.brier_raw), n3(t.brier_calibrated), n3(t.brier_constant), n3(t.ece_raw), n3(t.ece_calibrated)];
            })}
          />
          <div className="mt-3 grid gap-4 md:grid-cols-2">
            <ReliabilityChart t={cal.targets.ksi} />
            <ReliabilityChart t={cal.targets.fatal} />
          </div>
          {cal.per_year && (
            <Note tone="warn">
              Label drift shows up as expected: serious-or-fatal predicted vs real,{" "}
              {cal.per_year.map((y) => `${y.year} ${p0(y.predicted_ksi)} vs ${p0(y.actual_ksi)}`).join(", ")}. The real share
              keeps rising because of the police reporting change (CRASH/COPA), not because roads got worse; fatal, which is not
              affected, stays on target.
            </Note>
          )}
        </div>
      ) : (
        <Note tone="warn">Run pipeline/06b_calibrate.py to produce the calibration.</Note>
      )}
    </Card>
  );
}

function ForecastCard({ f }: { f: Results["hotspot_forecast"] }) {
  if (!f.ranking_metrics) return null;
  const names = Object.keys(f.ranking_metrics);
  return (
    <Card title="Hotspot forecast (a negative result)">
      <Table
        head={["Ranker", "Spearman", "Top-100 overlap", "Top-500 overlap"]}
        rows={names.map((n) => [n, n3(f.ranking_metrics![n].spearman), `${f.ranking_metrics![n]["overlap_top100_%"]}%`, `${f.ranking_metrics![n]["overlap_top500_%"]}%`])}
        highlight={0}
      />
      <Note tone="finding">
        The model ranks hotspots no better than &quot;most collisions in the past&quot; (Spearman{" "}
        {n3(f.ranking_metrics[names[0]].spearman)} vs {n3(f.ranking_metrics["Baseline: past collision count"]?.spearman ?? 0)}), but
        predicts the level of harm better (mean error {f.mae?.model.toFixed(2)} vs {f.mae?.same_as_past.toFixed(2)} for &quot;same as
        before&quot;). Hotspots are persistent places: road and vehicle details add little beyond the past count.
      </Note>
      {f.backtest && <ForecastBacktest b={f.backtest} />}
    </Card>
  );
}

/** Forecast against what happened, hotspot by hotspot, on years the model never saw. */
function ForecastBacktest({ b }: { b: Backtest }) {
  const axis = { fontSize: 11, fill: "#64748b" };
  // axes stop at the 97th percentile: a handful of very large hotspots would squash the rest into a corner
  const values = b.points.flatMap((p) => [p.predicted, p.actual]).sort((x, y) => x - y);
  const cap = Math.max(1, Math.ceil(values[Math.floor(0.97 * (values.length - 1))] ?? 1));
  const outside = b.points.filter((p) => p.predicted > cap || p.actual > cap).length;
  const bins = b.bins.map((x, i) => ({ ...x, bin: i + 1 }));
  return (
    <div className="mt-4 space-y-3">
      <h3 className="text-sm font-semibold text-slate-800">
        Predicted vs actual, hotspot by hotspot (history {b.years.history} → outcome {b.years.outcome})
      </h3>
      <div className="grid gap-3 sm:grid-cols-2">
        <Metric label="Close to reality: model" value={p0(b.share_close.model)} hint={b.close_rule} />
        <Metric label="Close to reality: 'same as the past'" value={p0(b.share_close.same_as_past)} hint={b.close_rule} />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <div>
          <div className="mb-1 text-xs font-medium text-slate-600">
            Each dot is a hotspot ({b.points.length} drawn at random): harm per year predicted vs actual
          </div>
          <ResponsiveContainer width="100%" height={260}>
            <ScatterChart margin={{ top: 5, right: 10, left: -10, bottom: 10 }}>
              <CartesianGrid stroke="#e2e8f0" />
              <XAxis dataKey="predicted" type="number" name="predicted" tick={axis} domain={[0, cap]} allowDataOverflow
                label={{ value: "predicted", position: "insideBottom", offset: -5, fontSize: 11, fill: "#64748b" }} />
              <YAxis dataKey="actual" type="number" name="actual" tick={axis} domain={[0, cap]} allowDataOverflow
                label={{ value: "actual", angle: -90, position: "insideLeft", offset: 20, fontSize: 11, fill: "#64748b" }} />
              <Tooltip formatter={(v) => Number(v).toFixed(1)} />
              <ReferenceLine segment={[{ x: 0, y: 0 }, { x: cap, y: cap }]} stroke="#94a3b8" strokeDasharray="4 4" />
              <Scatter data={b.points} fill="#e15759" fillOpacity={0.35} />
            </ScatterChart>
          </ResponsiveContainer>
        </div>
        <div>
          <div className="mb-1 text-xs font-medium text-slate-600">
            Hotspots in 10 groups, from lowest to highest forecast: average harm per year
          </div>
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={bins} margin={{ top: 5, right: 10, left: -15, bottom: 10 }}>
              <CartesianGrid stroke="#e2e8f0" />
              <XAxis dataKey="bin" tick={axis} />
              <YAxis tick={axis} />
              <Tooltip formatter={(v) => Number(v).toFixed(2)} labelFormatter={(v) => `group ${v}`} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Line dataKey="actual" name="actual" stroke="#2ca02c" strokeWidth={2.5} />
              <Line dataKey="predicted" name="model forecast" stroke="#e15759" />
              <Line dataKey="past" name="same as the past" stroke="#4c78a8" strokeDasharray="4 4" />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>
      <Caption>
        Left: dots on the dashed line were predicted exactly; the cloud around it is the year-to-year noise of small
        places{outside ? ` (${outside} larger hotspots are beyond the axes)` : ""}. Right: the model slightly underestimates every group, while &quot;same as the past&quot; overestimates
        them (collisions fell nationally after 2022); the model is closer in most groups. Both lines rise in the same
        order as the actual one, which is why the model ranks hotspots no better than the past count.
      </Caption>
    </div>
  );
}

function LimitsCard() {
  const limits: [string, string][] = [
    ["No traffic volume", "STATS19 has no traffic counts, so a busy junction records more collisions without being more dangerous per vehicle. Hotspots show where collisions concentrate, not risk per journey."],
    ["Severity reporting changed", "The serious-or-fatal share rises from 15% (2015) to 26% (2025) as police forces moved to CRASH/COPA. Long-term severity trends are not comparable year to year."],
    ["Junction detail format changed in 2024", "From 2024 the junction field is recorded differently: missing values go from 0% (2015) to 7% (2024) and 8% (2025)."],
    ["Reported collisions only", "Collisions with injuries reported to the police. Damage-only collisions and unreported injuries are not in the data."],
    ["Probabilities describe a collision, not a place", "The severity model answers 'if a collision of this kind happens, how bad is it likely to be', not how likely a collision is."],
  ];
  return (
    <Card title="Limits">
      <dl className="space-y-2 text-sm">
        {limits.map(([t, d]) => (
          <div key={t}>
            <dt className="font-medium text-slate-800">{t}</dt>
            <dd className="text-slate-600">{d}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

function DataCard() {
  return (
    <Card title="Data and tools">
      <p className="text-sm text-slate-700">
        UK STATS19 road safety data, Department for Transport, Open Government Licence v3.0: 9.1 M collisions, 16.3 M vehicles,
        12.1 M casualties (1979-2025); 1,251,627 collisions from 2015 used here. Codes labelled with the DfT STATS20 guide.
      </p>
      <p className="mt-2 text-sm text-slate-700">
        PySpark and pandas for processing, scikit-learn (HDBSCAN, gradient boosting) for models, PostgreSQL + PostGIS for
        storage and spatial search, FastAPI for the API, Next.js, Leaflet and Recharts for the interface.
      </p>
    </Card>
  );
}
