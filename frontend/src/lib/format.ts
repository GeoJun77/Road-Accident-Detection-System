import type { RiskLevel } from "./api";

export const RISK_COLOR: Record<RiskLevel, string> = {
  Critical: "#7f1d1d",
  High: "#e15759",
  Medium: "#f28e2b",
  Low: "#edc948",
};
export const SEVERITY_COLOR: Record<number, string> = { 1: "#7f1d1d", 2: "#e15759", 3: "#f28e2b" };
export const SEVERITY_NAME: Record<number, string> = { 1: "Fatal", 2: "Serious", 3: "Slight" };
export const FORECAST_RAMP = ["#7f1d1d", "#e15759", "#f28e2b", "#edc948"]; // highest forecast quarter first
export const NO_DATA_COLOR = "#a0a0a0";
export const GB_CENTER: [number, number] = [54.4, -3.0];
export const GB_ZOOM = 6;

/** Monday first, as people read a week; STATS19 codes 1 = Sunday ... 7 = Saturday. */
export const DAY_ORDER = [2, 3, 4, 5, 6, 7, 1];

const nf = new Intl.NumberFormat("en-GB");
export const fmt = (n: number | null | undefined, digits = 0) =>
  n === null || n === undefined || Number.isNaN(n)
    ? "–"
    : digits
      ? n.toLocaleString("en-GB", { minimumFractionDigits: digits, maximumFractionDigits: digits })
      : nf.format(Math.round(n));
export const pct = (share: number | null | undefined, digits = 0) =>
  share === null || share === undefined ? "–" : `${(100 * share).toFixed(digits)}%`;

export function formatDate(ts: string, withTime = true): string {
  // Timestamps are local clock times without a zone: show them as recorded, never shifted.
  const [d, t] = ts.split("T");
  const [y, m, day] = d.split("-");
  const month = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][
    Number(m) - 1
  ];
  return `${Number(day)} ${month} ${y}${withTime && t ? ` ${t.slice(0, 5)}` : ""}`;
}

/** Marker radius in pixels: grows with the square root of the collision count. */
export const markerRadius = (n: number) => Math.min(16, Math.max(3, 3 + Math.sqrt(n) / 1.5));

/** Colour between white and a strong colour, for heat grids. t in [0, 1]. */
export function ramp(t: number, to = [127, 39, 4], from = [255, 245, 235]): string {
  const c = from.map((f, i) => Math.round(f + (to[i] - f) * Math.max(0, Math.min(1, t))));
  return `rgb(${c[0]}, ${c[1]}, ${c[2]})`;
}

/** Expected vs actual harm: within max(1 point, 25%) of the expectation counts as "as expected". */
export type Surprise = "higher" | "as_expected" | "lower";
export const SURPRISE_COLOR: Record<Surprise, string> = { higher: "#d62728", as_expected: "#6b8fb5", lower: "#2ca02c" };
export const SURPRISE_NAME: Record<Surprise, string> = {
  higher: "Worse than expected",
  as_expected: "As expected (±25%)",
  lower: "Better than expected",
};
export function surprise(expected: number, actual: number): Surprise {
  const diff = actual - expected;
  if (Math.abs(diff) <= Math.max(1, 0.25 * expected)) return "as_expected";
  return diff > 0 ? "higher" : "lower";
}
/** Signed change in percent, e.g. "+49%"; "new" when there was nothing before. */
export const change = (before: number, after: number) =>
  before > 0 ? `${after >= before ? "+" : "−"}${Math.abs(Math.round((100 * (after - before)) / before))}%` : after > 0 ? "new" : "0%";
