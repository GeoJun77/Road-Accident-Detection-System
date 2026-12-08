"use client";

import { useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Caption, Card, DayHourGrid, ErrorBox, Field, Metric, PageHeader, Segmented, Select, Spinner, YearRange } from "@/components/ui";
import { apiPath, type DayHour, useApi } from "@/lib/api";
import { fmt } from "@/lib/format";
import { useMeta } from "@/lib/meta";

type Rate = { n: number; ksi_pct: number; fatal_pct?: number };
type Stats = {
  scope: { y0: number; y1: number; district: string | null; name: string };
  totals: { collisions: number; fatal: number; serious: number; hotspots: number };
  per_year: { year: number; collisions: number; ksi_pct: number }[];
  hour_day: DayHour[];
  road_users: (Rate & { name: string })[];
  speed_limits: (Rate & { speed_limit: number })[];
  conditions: Record<string, (Rate & { code: number; label: string })[]>;
  districts?: { district: string; name: string; collisions: number; fatal: number; ksi_pct: number; critical: number }[];
};

const axis = { fontSize: 11, fill: "#64748b" };
const pctFmt = (v: unknown) => `${Number(v).toFixed(1)}%`;

export function StatisticsView() {
  const { meta } = useMeta();
  const [years, setYears] = useState<[number, number]>([2015, 2025]);
  const [district, setDistrict] = useState("");
  const [gridBy, setGridBy] = useState<"n" | "ksi_pct">("n");
  const [condition, setCondition] = useState("light");
  const [rankBy, setRankBy] = useState<"collisions" | "fatal" | "critical">("collisions");

  const { data, error, loading } = useApi<Stats>(apiPath("/stats", { y0: years[0], y1: years[1], district }));

  const districts = useMemo(
    () =>
      [...(data?.districts ?? [])]
        .sort((a, b) => b[rankBy] - a[rankBy] || b.collisions - a.collisions)
        .slice(0, 20),
    [data, rankBy],
  );

  return (
    <>
      <PageHeader title="Statistics">
        When, where and to whom collisions happen, for Great Britain or one local authority district.
      </PageHeader>
      <ErrorBox error={error} />

      <div className="mb-4 flex flex-wrap items-end gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <Field label="Years">
          <YearRange value={years} onChange={setYears} />
        </Field>
        <div className="w-72">
          <Field label="District">
            <Select
              value={district}
              onChange={setDistrict}
              options={[
                { value: "", label: "All of Great Britain" },
                ...(meta?.districts ?? []).map((d) => ({ value: d.code, label: d.name })),
              ]}
            />
          </Field>
        </div>
        {loading && <Spinner label="Updating…" />}
      </div>

      {!data ? (
        !error && <Spinner />
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Metric label={`Collisions, ${data.scope.name}`} value={fmt(data.totals.collisions)} />
            <Metric label="Fatal" value={fmt(data.totals.fatal)} accent="#7f1d1d" />
            <Metric label="Serious" value={fmt(data.totals.serious)} accent="#e15759" />
            <Metric label="Hotspots with collisions" value={fmt(data.totals.hotspots)} />
          </div>

          <Card title="Collisions per year">
            <ResponsiveContainer width="100%" height={260}>
              <ComposedChart data={data.per_year} margin={{ top: 5, right: 5, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke="#e2e8f0" />
                <XAxis dataKey="year" tick={axis} tickLine={false} />
                <YAxis yAxisId="n" tick={axis} tickLine={false} axisLine={false} tickFormatter={(v) => fmt(v)} />
                <YAxis yAxisId="k" orientation="right" tick={axis} tickLine={false} axisLine={false} unit="%" domain={["auto", "auto"]} />
                <Tooltip formatter={(v, name) => (name === "Collisions" ? fmt(Number(v)) : pctFmt(v))} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar yAxisId="n" dataKey="collisions" name="Collisions" fill="#9ecae9" radius={[3, 3, 0, 0]} />
                <Line yAxisId="k" dataKey="ksi_pct" name="% serious or fatal" stroke="#b91c1c" strokeWidth={2} dot={{ r: 3 }} />
              </ComposedChart>
            </ResponsiveContainer>
            <Caption>2020-2021: COVID lockdowns. {meta?.notes.severity_trend}</Caption>
          </Card>

          <Card>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-800">When collisions happen</h2>
              <Segmented
                value={gridBy}
                onChange={setGridBy}
                options={[
                  { value: "n", label: "Number of collisions" },
                  { value: "ksi_pct", label: "% serious or fatal" },
                ]}
              />
            </div>
            <DayHourGrid
              data={data.hour_day}
              dayLabels={meta?.labels.day_of_week ?? {}}
              value={gridBy}
              to={gridBy === "n" ? undefined : [103, 0, 13]}
            />
            <Caption>
              Most collisions happen in the rush hours; the most severe ones happen at night, when roads are emptier and
              faster. Hover a cell for its numbers.
            </Caption>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Road users: share serious or fatal">
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={data.road_users} layout="vertical" margin={{ left: 10, right: 10 }}>
                  <CartesianGrid horizontal={false} stroke="#e2e8f0" />
                  <XAxis type="number" tick={axis} unit="%" tickLine={false} />
                  <YAxis type="category" dataKey="name" tick={axis} width={100} tickLine={false} axisLine={false} />
                  <Tooltip formatter={pctFmt} cursor={{ fill: "#f1f5f9" }} />
                  <Bar dataKey="ksi_pct" name="% serious or fatal" radius={[0, 3, 3, 0]}>
                    {data.road_users.map((u) => (
                      <Cell key={u.name} fill={u.name === "All collisions" ? "#9ecae9" : "#e15759"} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
              <Caption>Share of collisions involving each road user that are serious or fatal.</Caption>
            </Card>
            <Card title="Speed limit: share fatal">
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={data.speed_limits} margin={{ left: -10, right: 10 }}>
                  <CartesianGrid vertical={false} stroke="#e2e8f0" />
                  <XAxis dataKey="speed_limit" tick={axis} tickLine={false} unit=" mph" />
                  <YAxis tick={axis} unit="%" tickLine={false} axisLine={false} />
                  <Tooltip formatter={(v) => `${Number(v).toFixed(2)}%`} cursor={{ fill: "#f1f5f9" }} />
                  <Bar dataKey="fatal_pct" name="% fatal" fill="#7f1d1d" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
              <Caption>Fatal share by speed limit: the strongest driver of severity in the model too.</Caption>
            </Card>
          </div>

          <Card>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-800">Conditions: share serious or fatal</h2>
              <Segmented
                value={condition}
                onChange={setCondition}
                options={(meta?.conditions ?? []).map((c) => ({ value: c.key, label: c.label }))}
              />
            </div>
            <ResponsiveContainer width="100%" height={Math.max(160, 34 * (data.conditions[condition]?.length ?? 4))}>
              <BarChart data={data.conditions[condition] ?? []} layout="vertical" margin={{ left: 10, right: 10 }}>
                <CartesianGrid horizontal={false} stroke="#e2e8f0" />
                <XAxis type="number" tick={axis} unit="%" tickLine={false} />
                <YAxis type="category" dataKey="label" tick={axis} width={140} tickLine={false} axisLine={false} />
                <Tooltip
                  formatter={(v, _n, item) => [`${pctFmt(v)} of ${fmt((item.payload as Rate).n)} collisions`, "Serious or fatal"]}
                  cursor={{ fill: "#f1f5f9" }}
                />
                <Bar dataKey="ksi_pct" fill="#f28e2b" radius={[0, 3, 3, 0]} />
              </BarChart>
            </ResponsiveContainer>
            <Caption>Groups with fewer than 50 collisions are hidden.</Caption>
          </Card>

          {data.districts && (
            <Card>
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-slate-800">Districts (top 20)</h2>
                <Segmented
                  value={rankBy}
                  onChange={setRankBy}
                  options={[
                    { value: "collisions", label: "Collisions" },
                    { value: "fatal", label: "Fatal" },
                    { value: "critical", label: "Critical hotspots" },
                  ]}
                />
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <tr>
                      {["District", "Collisions", "Fatal", "% serious or fatal", "Critical hotspots"].map((h) => (
                        <th key={h} className="px-2 py-2 font-medium">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {districts.map((d) => (
                      <tr
                        key={d.district}
                        onClick={() => setDistrict(d.district)}
                        className="cursor-pointer border-b border-slate-100 hover:bg-slate-50"
                        title="Show this district"
                      >
                        <td className="px-2 py-1.5">{d.name}</td>
                        <td className="px-2 py-1.5 tabular-nums">{fmt(d.collisions)}</td>
                        <td className="px-2 py-1.5 tabular-nums">{fmt(d.fatal)}</td>
                        <td className="px-2 py-1.5 tabular-nums">{d.ksi_pct.toFixed(1)}%</td>
                        <td className="px-2 py-1.5 tabular-nums">{d.critical}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Caption>
                Click a district to see its statistics. Raw counts favour large and busy districts: there is no
                population or traffic data to normalise by.
              </Caption>
            </Card>
          )}
        </div>
      )}
    </>
  );
}
