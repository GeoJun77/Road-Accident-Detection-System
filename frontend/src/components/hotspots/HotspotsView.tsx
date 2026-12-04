"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useMemo, useState } from "react";
import { CompareBars, PerYearChart } from "@/components/charts";
import {
  Caption,
  Card,
  Chips,
  DayHourGrid,
  ErrorBox,
  Field,
  Metric,
  PageHeader,
  Segmented,
  Select,
  Spinner,
  Toggle,
  YearRange,
} from "@/components/ui";
import { apiPath, type HeatCell, type Hotspot, type HotspotDetail, type RiskLevel, useApi } from "@/lib/api";
import { FORECAST_RAMP, fmt, NO_DATA_COLOR, RISK_COLOR } from "@/lib/format";
import { useMeta } from "@/lib/meta";

const HotspotMap = dynamic(() => import("@/components/maps/HotspotMap"), {
  ssr: false,
  loading: () => <div className="grid h-full place-items-center text-sm text-slate-500">Loading the map…</div>,
});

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
  const [colourBy, setColourBy] = useState<"risk" | "forecast">("risk");
  const [showHeat, setShowHeat] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);

  const filter = { y0: years[0], y1: years[1], road_user: roadUser, light };
  const list = useApi<Hotspot[]>(apiPath("/hotspots", { ...filter, levels }));
  const heat = useApi<HeatCell[]>(showHeat ? apiPath("/heatmap", filter) : null);
  const hotspots = useMemo(() => list.data ?? [], [list.data]);

  // a hotspot no longer shown after a filter change is deselected
  const selected = hotspots.find((h) => h.cluster_id === selectedId) ?? null;
  const detail = useApi<HotspotDetail>(selected ? apiPath(`/hotspots/${selected.cluster_id}`, filter) : null);

  const coloured = useMemo(() => {
    if (colourBy === "risk") return hotspots.map((h) => ({ ...h, color: RISK_COLOR[h.risk_level] }));
    // forecast: quarters of the forecast rank among the hotspots shown (darkest = highest forecast)
    const ranked = hotspots.filter((h) => h.forecast_rank !== null).sort((a, b) => a.forecast_rank! - b.forecast_rank!);
    const quarter = new Map(ranked.map((h, i) => [h.cluster_id, Math.min(3, Math.floor((4 * i) / ranked.length))]));
    return hotspots.map((h) => ({
      ...h,
      color: quarter.has(h.cluster_id) ? FORECAST_RAMP[quarter.get(h.cluster_id)!] : NO_DATA_COLOR,
    }));
  }, [hotspots, colourBy]);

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
      <ErrorBox error={metaError ?? list.error} />

      <div className="grid gap-4 lg:grid-cols-[260px_1fr]">
        {/* ------------------------------------------------------------ filters */}
        <Card className="h-fit space-y-4">
          <Field label="Years">
            <YearRange value={years} onChange={setYears} />
          </Field>
          <Field
            label="Risk level"
            hint={`Critical = top 5% of hotspots by severity-weighted score (${meta ? fmt(meta.counts.critical) : "…"} places).`}
          >
            <Chips
              options={(meta?.risk_levels ?? ["Critical", "High", "Medium", "Low"]).map((r) => ({ value: r, label: r }))}
              value={levels}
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
            <Segmented
              value={colourBy}
              onChange={setColourBy}
              options={[
                { value: "risk", label: "Risk level" },
                { value: "forecast", label: "Forecast 2026-28" },
              ]}
            />
          </Field>
          <Toggle checked={showHeat} onChange={setShowHeat} label="All collisions as a heatmap" />
          <Legend colourBy={colourBy} />
        </Card>

        {/* ------------------------------------------------------------ numbers + map */}
        <div className="min-w-0 space-y-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Metric label="Hotspots shown" value={fmt(hotspots.length)} />
            <Metric label={`Collisions in them (${years[0]}-${years[1]})`} value={fmt(totals.n)} />
            <Metric label="Fatal" value={fmt(totals.fatal)} accent="#7f1d1d" />
            <Metric label="Serious" value={fmt(totals.serious)} accent="#e15759" />
          </div>
          <div className="relative h-[560px] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <HotspotMap
              hotspots={coloured}
              selected={selected}
              collisions={detail.data?.collisions ?? []}
              heat={showHeat ? (heat.data ?? null) : null}
              viewKey={`${levels.join()}|${years.join()}|${roadUser}|${light}`}
              onSelect={setSelectedId}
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

          {!selected ? (
            <Card title="Most collisions in the selected period">
              <p className="mb-3 text-sm text-slate-500">Click a hotspot on the map, or a row, to see why it is dangerous.</p>
              <TopTable rows={top} onSelect={setSelectedId} />
            </Card>
          ) : (
            <Detail detail={detail.data} loading={detail.loading} error={detail.error} onBack={() => setSelectedId(null)} />
          )}
        </div>
      </div>
    </>
  );
}

function Legend({ colourBy }: { colourBy: "risk" | "forecast" }) {
  const items =
    colourBy === "risk"
      ? Object.entries(RISK_COLOR).map(([k, c]) => [k, c])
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
  if (error) return <ErrorBox error={error} />;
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
        <Link
          href={apiSearchLink(h.lat, h.lon)}
          className="rounded-lg bg-slate-900 px-3 py-2 text-sm font-medium text-white hover:bg-slate-700"
        >
          Search all collisions within 500 m →
        </Link>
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

const apiSearchLink = (lat: number, lon: number) =>
  `/search?lat=${lat.toFixed(5)}&lon=${lon.toFixed(5)}&radius=500`;
