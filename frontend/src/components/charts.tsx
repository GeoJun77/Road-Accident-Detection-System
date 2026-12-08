"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { SEVERITY_COLOR } from "@/lib/format";

const axis = { fontSize: 11, fill: "#64748b" };

/** Collisions per year stacked by severity (fatal at the bottom). */
export function PerYearChart({ data }: { data: { year: number; fatal: number; serious: number; slight: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={data} margin={{ top: 5, right: 5, left: -20, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke="#e2e8f0" />
        <XAxis dataKey="year" tick={axis} tickLine={false} />
        <YAxis tick={axis} allowDecimals={false} tickLine={false} axisLine={false} />
        <Tooltip cursor={{ fill: "#f1f5f9" }} />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <Bar dataKey="fatal" name="Fatal" stackId="s" fill={SEVERITY_COLOR[1]} />
        <Bar dataKey="serious" name="Serious" stackId="s" fill={SEVERITY_COLOR[2]} />
        <Bar dataKey="slight" name="Slight" stackId="s" fill={SEVERITY_COLOR[3]} radius={[3, 3, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Horizontal grouped bars: one place against Great Britain, in % of collisions. */
export function CompareBars({
  data,
  aName,
  bName,
  aColor = "#e15759",
  bColor = "#9ecae9",
  height = 260,
}: {
  data: { factor: string; a: number; b: number }[];
  aName: string;
  bName: string;
  aColor?: string;
  bColor?: string;
  height?: number;
}) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout="vertical" margin={{ top: 0, right: 10, left: 10, bottom: 0 }}>
        <CartesianGrid horizontal={false} stroke="#e2e8f0" />
        <XAxis type="number" tick={axis} unit="%" tickLine={false} />
        <YAxis type="category" dataKey="factor" tick={axis} width={130} tickLine={false} axisLine={false} />
        <Tooltip formatter={(v) => `${Number(v).toFixed(1)}%`} cursor={{ fill: "#f1f5f9" }} />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <Bar dataKey="a" name={aName} fill={aColor} radius={[0, 3, 3, 0]} />
        <Bar dataKey="b" name={bName} fill={bColor} radius={[0, 3, 3, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}
