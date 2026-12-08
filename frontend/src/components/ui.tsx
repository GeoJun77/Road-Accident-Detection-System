"use client";

import { DAY_ORDER, fmt, ramp } from "@/lib/format";
import type { DayHour } from "@/lib/api";

export function PageHeader({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="mb-5">
      <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
      {children && <p className="mt-1 max-w-4xl text-sm text-slate-600">{children}</p>}
    </div>
  );
}

export function Card({ title, children, className = "" }: { title?: string; children: React.ReactNode; className?: string }) {
  return (
    <section className={`rounded-xl border border-slate-200 bg-white p-4 shadow-sm ${className}`}>
      {title && <h2 className="mb-3 text-sm font-semibold text-slate-800">{title}</h2>}
      {children}
    </section>
  );
}

export function Metric({ label, value, hint, accent }: { label: string; value: React.ReactNode; hint?: string; accent?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm" title={hint}>
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div
        className="mt-1 text-2xl font-semibold tabular-nums"
        data-accent={accent ? "" : undefined} // night mode lightens accents (globals.css)
        style={{ "--accent": accent, color: accent ?? "var(--color-slate-900)" } as React.CSSProperties}
      >
        {value}
      </div>
    </div>
  );
}

export function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs font-medium text-slate-600" title={hint}>
        {label}
      </span>
      {children}
    </label>
  );
}

const inputCls =
  "w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-900 shadow-sm focus:border-slate-500 focus:outline-none";

export function Select<T extends string | number>({
  value,
  onChange,
  options,
}: {
  value: T;
  onChange: (v: T) => void;
  options: { value: T; label: string }[];
}) {
  return (
    <select
      className={inputCls}
      value={String(value)}
      onChange={(e) => {
        const o = options.find((x) => String(x.value) === e.target.value);
        if (o) onChange(o.value);
      }}
    >
      {options.map((o) => (
        <option key={String(o.value)} value={String(o.value)}>
          {o.label}
        </option>
      ))}
    </select>
  );
}

export function YearRange({
  value,
  onChange,
  first = 2015,
  last = 2025,
}: {
  value: [number, number];
  onChange: (v: [number, number]) => void;
  first?: number;
  last?: number;
}) {
  const years = Array.from({ length: last - first + 1 }, (_, i) => first + i);
  return (
    <div className="flex items-center gap-2">
      <Select value={value[0]} onChange={(y) => onChange([y, Math.max(y, value[1])])} options={years.map((y) => ({ value: y, label: String(y) }))} />
      <span className="text-slate-400">–</span>
      <Select value={value[1]} onChange={(y) => onChange([Math.min(y, value[0]), y])} options={years.map((y) => ({ value: y, label: String(y) }))} />
    </div>
  );
}

/** Buttons that toggle; `multi` allows several at once (at least one stays on). */
export function Chips<T extends string | number>({
  options,
  value,
  onChange,
  colors,
}: {
  options: { value: T; label: string }[];
  value: T[];
  onChange: (v: T[]) => void;
  colors?: Partial<Record<string, string>>;
}) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {options.map((o) => {
        const on = value.includes(o.value);
        const c = colors?.[String(o.value)] ?? "#334155";
        return (
          <button
            key={String(o.value)}
            type="button"
            onClick={() => {
              const next = on ? value.filter((v) => v !== o.value) : [...value, o.value];
              if (next.length) onChange(next);
            }}
            className="rounded-full border px-2.5 py-1 text-xs font-medium transition"
            style={on ? { background: c, borderColor: c, color: "white" } : { borderColor: "var(--color-slate-300)", color: "var(--color-slate-600)" }}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

export function Segmented<T extends string>({
  options,
  value,
  onChange,
}: {
  options: { value: T; label: string }[];
  value: T;
  onChange: (v: T) => void;
}) {
  return (
    <div className="inline-flex rounded-lg border border-slate-300 bg-slate-50 p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          onClick={() => onChange(o.value)}
          className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
            value === o.value ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800"
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <label className="flex cursor-pointer items-center gap-2 text-sm text-slate-700">
      <input type="checkbox" className="h-4 w-4 accent-slate-800" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
  );
}

export function Note({ children, tone = "info" }: { children: React.ReactNode; tone?: "info" | "warn" | "finding" }) {
  const cls = {
    info: "border-sky-200 bg-sky-50 text-sky-900",
    warn: "border-amber-200 bg-amber-50 text-amber-900",
    finding: "border-violet-200 bg-violet-50 text-violet-900",
  }[tone];
  return <div className={`rounded-lg border px-3 py-2 text-sm ${cls}`}>{children}</div>;
}

export function ErrorBox({ error }: { error?: string }) {
  if (!error) return null;
  return (
    <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
      The API did not answer: {error}
    </div>
  );
}

export function Spinner({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 text-sm text-slate-500">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-300 border-t-slate-700" />
      {label}
    </div>
  );
}

export const Caption = ({ children }: { children: React.ReactNode }) => (
  <p className="mt-2 text-xs leading-relaxed text-slate-500">{children}</p>
);

/** Day x hour grid, Monday at the top. `value` picks the field to colour by. */
export function DayHourGrid({
  data,
  dayLabels,
  value = "n",
  to,
}: {
  data: DayHour[];
  dayLabels: Record<string, string>;
  value?: "n" | "ksi_pct";
  to?: number[];
}) {
  const cell = new Map(data.map((d) => [`${d.day_of_week}-${d.hour}`, d]));
  const vals = data.map((d) => d[value] ?? 0);
  const max = Math.max(1, ...vals);
  const min = value === "n" ? 0 : Math.min(...vals);
  const hours = Array.from({ length: 24 }, (_, h) => h);
  return (
    <div className="overflow-x-auto">
      <div className="grid min-w-[560px] gap-px" style={{ gridTemplateColumns: "36px repeat(24, minmax(0, 1fr))" }}>
        <div />
        {hours.map((h) => (
          <div key={h} className="text-center text-[10px] text-slate-400">
            {h % 3 === 0 ? h : ""}
          </div>
        ))}
        {DAY_ORDER.map((day) => [
          <div key={`${day}-label`} className="pr-1 text-right text-[11px] leading-5 text-slate-500">
            {dayLabels[String(day)]}
          </div>,
          ...hours.map((h) => {
          const c = cell.get(`${day}-${h}`);
          const v = c?.[value] ?? 0;
          const t = max > min ? (v - min) / (max - min) : 0;
          return (
            <div
              key={`${day}-${h}`}
              className="h-5 rounded-[2px]"
              style={{ background: c ? ramp(t, to) : "var(--color-slate-50)" }}
              title={`${dayLabels[String(day)]} ${h}:00 · ${fmt(c?.n ?? 0)} collisions${
                c?.ksi_pct !== undefined ? ` · ${c.ksi_pct.toFixed(1)}% serious or fatal` : ""
              }`}
            />
          );
          }),
        ])}
      </div>
    </div>
  );
}
