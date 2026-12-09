"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import { CompareBars, PerYearChart } from "@/components/charts";
import {
  Caption,
  Card,
  Note,
  Chips,
  DayHourGrid,
  ErrorBox,
  Field,
  Metric,
  PageHeader,
  Select,
  Spinner,
  Toggle,
  YearRange,
} from "@/components/ui";
import { apiPath, type HeatCell, type Hotspot, type HotspotDetail, type RiskLevel, useApi } from "@/lib/api";
import {
  change,
  FORECAST_RAMP,
  fmt,
  NO_DATA_COLOR,
  RISK_COLOR,
  surprise,
  SURPRISE_COLOR,
  SURPRISE_NAME,
  type Surprise,
} from "@/lib/format";
import { useMeta } from "@/lib/meta";

const HotspotMap = dynamic(() => import("@/components/maps/HotspotMap"), {
  ssr: false,
  loading: () => <div className="grid h-full place-items-center text-sm text-slate-500">Loading the map…</div>,
});

type ColourBy = "risk" | "forecast" | "backtest";

const PROFILE_NAMES = {
  dark: "In darkness",
  wet: "Wet road",
  pedestrian: "Pedestrian involved",
  bicycle: "Bicycle involved",
  motorcycle: "Motorcycle involved",
  hgv: "HGV involved",
  junction: "At a junction",
} as const;

export function HotspotsView() {
  const { meta, error: metaError } = useMeta();
  const [years, setYears] = useState<[number, number]>([2015, 2025]);
  const [levels, setLevels] = useState<RiskLevel[]>(["Critical"]);
  const [roadUser, setRoadUser] = useState("all");
  const [light, setLight] = useState("all");
  const [colourBy, setColourBy] = useState<ColourBy>("risk");
  const [showHeat, setShowHeat] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false); // phones only: the filters fold away above the map
  // ?hotspot=8943 opens that hotspot: the selection lives in the URL so it can be shared
  const params = useSearchParams();
  const [selectedId, setSelectedId] = useState<number | null>(() => {
    const id = Number(params.get("hotspot"));
    return Number.isInteger(id) && id >= 0 && params.has("hotspot") ? id : null;
  });
  const select = (id: number | null) => {
    setSelectedId(id);
    const url = new URL(window.location.href);
    if (id === null) url.searchParams.delete("hotspot");
    else url.searchParams.set("hotspot", String(id));
    window.history.replaceState(null, "", url);
  };

  const filter = { y0: years[0], y1: years[1], road_user: roadUser, light };
  const detail = useApi<HotspotDetail>(selectedId !== null ? apiPath(`/hotspots/${selectedId}`, filter) : null);
  // a shared hotspot may not be Critical: its risk level joins the levels shown while it is open
  const pinned = selectedId !== null ? detail.data?.hotspot.risk_level : undefined;
  const shownLevels = pinned && !levels.includes(pinned) ? [...levels, pinned] : levels;
  const list = useApi<Hotspot[]>(apiPath("/hotspots", { ...filter, levels: shownLevels }));
  const heat = useApi<HeatCell[]>(showHeat ? apiPath("/heatmap", filter) : null);
  const hotspots = useMemo(() => list.data ?? [], [list.data]);
  const selected = hotspots.find((h) => h.cluster_id === selectedId) ?? null;

  const coloured = useMemo(() => {
    if (colourBy === "risk") return hotspots.map((h) => ({ ...h, color: RISK_COLOR[h.risk_level] }));
    if (colourBy === "backtest")
      return hotspots.map((h) => ({
        ...h,
        color:
          h.expected_2023_25 === undefined || h.actual_2023_25 === undefined
            ? NO_DATA_COLOR
            : SURPRISE_COLOR[surprise(h.expected_2023_25, h.actual_2023_25)],
      }));
    // forecast: quarters of the forecast rank among the hotspots shown (darkest = highest forecast)
    const ranked = hotspots.filter((h) => h.forecast_rank !== null).sort((a, b) => a.forecast_rank! - b.forecast_rank!);
    const quarter = new Map(ranked.map((h, i) => [h.cluster_id, Math.min(3, Math.floor((4 * i) / ranked.length))]));
    return hotspots.map((h) => ({
      ...h,
      color: quarter.has(h.cluster_id) ? FORECAST_RAMP[quarter.get(h.cluster_id)!] : NO_DATA_COLOR,
    }));
  }, [hotspots, colourBy]);

  const surprises = useMemo(() => {
    const n: Record<Surprise, number> = { higher: 0, as_expected: 0, lower: 0 };
    for (const h of hotspots)
      if (h.expected_2023_25 !== undefined && h.actual_2023_25 !== undefined) n[surprise(h.expected_2023_25, h.actual_2023_25)]++;
    return n;
  }, [hotspots]);

  const totals = useMemo(
    () =>
      hotspots.reduce(
        (t, h) => ({ n: t.n + h.n_period, fatal: t.fatal + h.fatal, serious: t.serious + h.serious }),
        { n: 0, fatal: 0, serious: 0 },
      ),
    [hotspots],
  );
  const top = useMemo(
    () => [...hotspots].sort((a, b) => b.n_period - a.n_period || b.fatal - a.fatal).slice(0, 15),
    [hotspots],
  );

  return (
    <>
      <PageHeader title="Road accident hotspots in Great Britain">
        {meta ? fmt(meta.counts.hotspots) : "…"} hotspots found by HDBSCAN in each local authority district: places of
        about 300 m with at least 20 collisions over 2015-2025, ranked by a severity-weighted score.
      </PageHeader>
      <QuickLinks />
      <ErrorBox error={metaError ?? list.error} />

      <button
        type="button"
        onClick={() => setFiltersOpen((o) => !o)}
        aria-expanded={filtersOpen}
        className="mb-3 flex w-full items-center justify-between rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium shadow-sm lg:hidden"
      >
        <span>
          Filters · <span className="text-slate-500">{shownLevels.join(", ")} · {years[0]}-{years[1]}</span>
        </span>
        <span aria-hidden>{filtersOpen ? "▲" : "▼"}</span>
      </button>

      <div className="grid gap-4 lg:grid-cols-[260px_1fr]">
        {/* ------------------------------------------------------------ filters */}
        <Card className={`h-fit space-y-4 ${filtersOpen ? "" : "hidden"} lg:block`}>
          <Field label="Years">
            <YearRange value={years} onChange={setYears} />
          </Field>
          <Field
            label="Risk level"
            hint={`Critical = top 5% of hotspots by severity-weighted score (${meta ? fmt(meta.counts.critical) : "…"} places).`}
          >
            <Chips
              options={(meta?.risk_levels ?? ["Critical", "High", "Medium", "Low"]).map((r) => ({ value: r, label: r }))}
              value={shownLevels}
              onChange={setLevels}
              colors={RISK_COLOR}
            />
          </Field>
          <Field label="Road user">
            <Select
              value={roadUser}
              onChange={setRoadUser}
              options={(meta?.road_users ?? [{ key: "all", label: "All collisions" }]).map((o) => ({ value: o.key, label: o.label }))}
            />
          </Field>
          <Field label="Light">
            <Select
              value={light}
              onChange={setLight}
              options={(meta?.light_scopes ?? [{ key: "all", label: "Day and night" }]).map((o) => ({ value: o.key, label: o.label }))}
            />
          </Field>
          <Field
            label="Colour hotspots by"
            hint={`The forecast exists for ${meta ? fmt(meta.counts.with_forecast) : "…"} hotspots still active in 2021-2025.`}
          >
            <Select
              value={colourBy}
              onChange={(v) => setColourBy(v as ColourBy)}
              options={[
                { value: "risk", label: "Risk level" },
                { value: "forecast", label: "Forecast 2026-28" },
                { value: "backtest", label: "Expected vs actual 2023-25" },
              ]}
            />
          </Field>
          <Toggle checked={showHeat} onChange={setShowHeat} label="All collisions as a heatmap" />
          <Legend colourBy={colourBy} surprises={surprises} />
        </Card>

        {/* ------------------------------------------------------------ numbers + map */}
        <div className="min-w-0 space-y-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Metric label="Hotspots shown" value={fmt(hotspots.length)} />
            <Metric label={`Collisions in them (${years[0]}-${years[1]})`} value={fmt(totals.n)} />
            <Metric label="Fatal" value={fmt(totals.fatal)} accent="#7f1d1d" />
            <Metric label="Serious" value={fmt(totals.serious)} accent="#e15759" />
          </div>
          <div className="relative h-[420px] overflow-hidden sm:h-[560px] rounded-xl border border-slate-200 bg-white shadow-sm">
            <HotspotMap
              hotspots={coloured}
              selected={selected}
              collisions={detail.data?.collisions ?? []}
              heat={showHeat ? (heat.data ?? null) : null}
              viewKey={`${shownLevels.join()}|${years.join()}|${roadUser}|${light}`}
              onSelect={select}
            />
            {(list.loading || (showHeat && heat.loading)) && (
              <div className="absolute right-3 top-3 z-[500] rounded-md bg-white/90 px-2 py-1 shadow">
                <Spinner label="Updating…" />
              </div>
            )}
          </div>
          <Caption>
            Marker size = collisions in {years[0]}-{years[1]}. Click a hotspot to zoom in and see its details.{" "}
            {meta?.notes.traffic}
          </Caption>
          {colourBy === "backtest" && (
            <Note>
              <b>Expected vs actual 2023-2025.</b> For each hotspot, its harm per year in 2015-2022 is what one would
              expect in 2023-2025 if nothing changed; the colour says what really happened (harm = fatal 10, serious 3,
              slight 1). Of the {fmt(hotspots.length)} hotspots shown, {fmt(surprises.as_expected)} behaved as expected,{" "}
              {fmt(surprises.higher)} got worse and {fmt(surprises.lower)} got better. The hotspots were found using all
              years, so this check is slightly favourable; the strict test, with hotspots found on 2015-2022 only, is on
              the Method page.
            </Note>
          )}

          {selectedId === null ? (
            <Card title="Most collisions in the selected period">
              <p className="mb-3 text-sm text-slate-500">Click a hotspot on the map, or a row, to see why it is dangerous.</p>
              <TopTable rows={top} onSelect={select} />
            </Card>
          ) : (
            <Detail detail={detail.data} loading={detail.loading} error={detail.error} onBack={() => select(null)} />
          )}
        </div>
      </div>
    </>
  );
}

const QUICK_LINKS = [
  { href: "/search", title: "Search a place", text: "Every collision within a radius, ranked by severity" },
  { href: "/statistics", title: "Statistics", text: "When, where and in what conditions" },
  { href: "/prediction", title: "Prediction", text: "How severe would a collision be? Which hotspots next?" },
  { href: "/method", title: "Method & limits", text: "How it was built and validated" },
];

/** Entry points to the other pages, under the title of the home page. */
function QuickLinks() {
  return (
    <div className="mb-4 grid grid-cols-2 gap-2 lg:grid-cols-4">
      {QUICK_LINKS.map((l) => (
        <Link
          key={l.href}
          href={l.href}
          className="rounded-xl border border-slate-200 bg-white px-3 py-2 shadow-sm transition hover:border-slate-400"
        >
          <div className="text-sm font-semibold text-slate-900">{l.title} →</div>
          <div className="hidden text-xs text-slate-500 sm:block">{l.text}</div>
        </Link>
      ))}
    </div>
  );
}

function Legend({ colourBy, surprises }: { colourBy: ColourBy; surprises: Record<Surprise, number> }) {
  const items =
    colourBy === "risk"
      ? Object.entries(RISK_COLOR).map(([k, c]) => [k, c])
      : colourBy === "backtest"
        ? (Object.keys(SURPRISE_NAME) as Surprise[]).map((k) => [`${SURPRISE_NAME[k]} · ${fmt(surprises[k])}`, SURPRISE_COLOR[k]])
        : [
          ["Highest forecast quarter", FORECAST_RAMP[0]],
          ["2nd quarter", FORECAST_RAMP[1]],
          ["3rd quarter", FORECAST_RAMP[2]],
          ["Lowest quarter", FORECAST_RAMP[3]],
          ["No forecast", NO_DATA_COLOR],
          ];
  return (
    <div className="space-y-1 border-t border-slate-100 pt-3">
      {items.map(([name, c]) => (
        <div key={name} className="flex items-center gap-2 text-xs text-slate-600">
          <span className="h-3 w-3 rounded-full border border-white shadow" style={{ background: c }} />
          {name}
        </div>
      ))}
    </div>
  );
}

function TopTable({ rows, onSelect }: { rows: Hotspot[]; onSelect: (id: number) => void }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
          <tr>
            {["Hotspot", "District", "Risk level", "Collisions", "Fatal", "Serious", "Forecast rank"].map((h) => (
              <th key={h} className="px-2 py-2 font-medium">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((h) => (
            <tr
              key={h.cluster_id}
              onClick={() => onSelect(h.cluster_id)}
              className="cursor-pointer border-b border-slate-100 hover:bg-slate-50"
            >
              <td className="px-2 py-1.5 font-medium tabular-nums">{h.cluster_id}</td>
              <td className="px-2 py-1.5">{h.district_name}</td>
              <td className="px-2 py-1.5">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full" style={{ background: RISK_COLOR[h.risk_level] }} />
                  {h.risk_level}
                </span>
              </td>
              <td className="px-2 py-1.5 tabular-nums">{fmt(h.n_period)}</td>
              <td className="px-2 py-1.5 tabular-nums">{h.fatal}</td>
              <td className="px-2 py-1.5 tabular-nums">{h.serious}</td>
              <td className="px-2 py-1.5 tabular-nums">{h.forecast_rank === null ? "–" : fmt(h.forecast_rank)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Detail({
  detail,
  loading,
  error,
  onBack,
}: {
  detail?: HotspotDetail;
  loading: boolean;
  error?: string;
  onBack: () => void;
}) {
  const { meta } = useMeta();
  const [copied, setCopied] = useState(false);
  if (error)
    return (
      <div className="space-y-2">
        <button type="button" onClick={onBack} className="text-sm text-slate-500 hover:text-slate-900">
          ← Back to all hotspots
        </button>
        <ErrorBox error={error} />
      </div>
    );
  if (!detail || loading) return <Spinner label="Loading the hotspot…" />;
  const h = detail.hotspot;
  const p = detail.profile;
  const profile = (Object.keys(PROFILE_NAMES) as (keyof typeof PROFILE_NAMES)[]).map((k) => ({
    factor: PROFILE_NAMES[k],
    a: 100 * (p.hotspot[k] ?? 0),
    b: 100 * (p.great_britain[k] ?? 0),
  }));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <button type="button" onClick={onBack} className="text-sm text-slate-500 hover:text-slate-900">
            ← Back to all hotspots
          </button>
          <h2 className="mt-1 text-xl font-semibold">
            Hotspot {h.cluster_id} ·{" "}
            <span style={{ color: RISK_COLOR[h.risk_level] }}>{h.risk_level}</span> · {h.district_name}
          </h2>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() =>
              navigator.clipboard?.writeText(window.location.href).then(() => {
                setCopied(true);
                setTimeout(() => setCopied(false), 2000);
              })
            }
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
          >
            {copied ? "Link copied ✓" : "Copy link to this hotspot"}
          </button>
          <Link
            href={apiSearchLink(h.lat, h.lon)}
            className="rounded-lg bg-slate-900 px-3 py-2 text-sm font-medium text-white hover:bg-slate-700"
          >
            Search all collisions within 500 m →
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Metric label="Collisions 2015-2025" value={fmt(h.n_accidents)} />
        <Metric label="Fatal / serious" value={`${h.n_fatal} / ${h.n_serious}`} />
        <Metric label="Risk score" value={`${h.risk_score.toFixed(1)} / 100`} hint="Percentile of the severity-weighted score." />
        <Metric
          label="Forecast 2026-2028"
          value={h.forecast_rank === null ? "none" : `rank ${fmt(h.forecast_rank)}`}
          hint="Severity-weighted collisions per year expected in 2026-2028, ranked among the hotspots active in 2021-2025 (1 = highest)."
        />
      </div>

      {detail.backtest && <ExpectedVsActual b={detail.backtest} forecast={h.forecast_score_per_year} />}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Collisions per year">
          <PerYearChart data={detail.per_year} />
          <Caption>{meta?.notes.severity_trend}</Caption>
        </Card>
        <Card title="When collisions happen">
          <DayHourGrid data={detail.when} dayLabels={meta?.labels.day_of_week ?? {}} />
          <Caption>Darker = more collisions. Hover a cell for the count.</Caption>
        </Card>
      </div>

      <Card
        title={`Profile of its collisions (usual speed limit: ${p.usual_speed_limit ?? "?"} mph)`}
      >
        <CompareBars data={profile} aName="This hotspot" bName="All of GB" />
      </Card>
    </div>
  );
}

/** What the past said about this hotspot, against what happened, and the forecast against the recent level. */
function ExpectedVsActual({ b, forecast }: { b: NonNullable<HotspotDetail["backtest"]>; forecast: number | null }) {
  const verdict = surprise(b.expected_2023_25, b.actual_2023_25);
  return (
    <Card title="Prediction vs reality (harm per year: fatal 10, serious 3, slight 1)">
      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <p className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">Checked against the data</p>
          <div className="grid grid-cols-3 gap-2">
            <Metric label="Expected 2023-25" value={fmt(b.expected_2023_25, 1)} hint="Its 2015-2022 rate: what the past predicted." />
            <Metric label="Actual 2023-25" value={fmt(b.actual_2023_25, 1)} />
            <Metric label="Difference" value={change(b.expected_2023_25, b.actual_2023_25)} accent={SURPRISE_COLOR[verdict]} />
          </div>
          <p
            className="mt-2 text-sm font-medium"
            data-accent
            style={{ color: SURPRISE_COLOR[verdict], ["--accent" as string]: SURPRISE_COLOR[verdict] }}
          >
            {SURPRISE_NAME[verdict]}
          </p>
        </div>
        <div>
          <p className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">Forecast (not checkable yet)</p>
          <div className="grid grid-cols-3 gap-2">
            <Metric label="Recent 2021-25" value={fmt(b.recent_2021_25, 1)} />
            <Metric label="Forecast 2026-28" value={forecast === null ? "none" : fmt(forecast, 1)} hint="Gradient-boosting forecast from its 2021-2025 history." />
            <Metric label="Change" value={forecast === null ? "–" : change(b.recent_2021_25, forecast)} />
          </div>
          <p className="mt-2 text-sm text-slate-500">
            {forecast === null ? "No forecast: the place was not active as a hotspot in 2021-2025." : "2026-2028 has not happened yet."}
          </p>
        </div>
      </div>
      <Caption>
        The left side is a check on real data; the right side is a forecast. Small hotspots vary a lot from year to year,
        so a single place can miss by a wide margin even when the ranking works well overall.
      </Caption>
    </Card>
  );
}

const apiSearchLink = (lat: number, lon: number) =>
  `/search?lat=${lat.toFixed(5)}&lon=${lon.toFixed(5)}&radius=500`;
