import { useEffect, useState } from "react";

// ------------------------------------------------------------------ types returned by the FastAPI backend
export type Option = { key: string; label: string };
export type RiskLevel = "Critical" | "High" | "Medium" | "Low";
export type LabelTable = Record<string, string>;

export type Meta = {
  years: { first: number; last: number };
  counts: { hotspots: number; critical: number; with_forecast: number; critical_with_forecast: number };
  districts: { code: string; name: string; n: number }[];
  labels: Record<
    "severity" | "day_of_week" | "light" | "weather" | "surface" | "road_type" | "urban_rural" | "junction",
    LabelTable
  >;
  risk_levels: RiskLevel[];
  speed_limits: number[];
  road_users: Option[];
  light_scopes: Option[];
  conditions: Option[];
  notes: { severity_trend: string; traffic: string };
};

export type Hotspot = {
  cluster_id: number;
  district: string;
  district_name: string;
  risk_level: RiskLevel;
  risk_score: number;
  n_accidents: number;
  diameter_m: number;
  forecast_rank: number | null;
  forecast_score_per_year: number | null;
  lon: number;
  lat: number;
  n_period: number;
  fatal: number;
  serious: number;
} & Partial<Backtest>;

/** Harm per year (fatal 10, serious 3, slight 1): 2015-2022 rate, what happened in 2023-2025, 2021-2025 rate. */
export type Backtest = { expected_2023_25: number; actual_2023_25: number; recent_2021_25: number };

export type Profile = Record<
  "dark" | "wet" | "pedestrian" | "bicycle" | "motorcycle" | "hgv" | "junction",
  number | null
>;
export type DayHour = { day_of_week: number; hour: number; n: number; ksi_pct?: number };
export type CollisionPoint = {
  accident_index: string;
  accident_ts: string;
  accident_severity: 1 | 2 | 3;
  lat: number;
  lon: number;
};

export type HotspotDetail = {
  backtest: Backtest | null;
  hotspot: Omit<Hotspot, "n_period" | "fatal" | "serious" | keyof Backtest> & {
    n_fatal: number;
    n_serious: number;
    weighted_score: number;
  };
  per_year: { year: number; fatal: number; serious: number; slight: number }[];
  when: DayHour[];
  profile: { hotspot: Profile; great_britain: Profile; usual_speed_limit: number | null };
  collisions: CollisionPoint[];
};

export type HeatCell = { lat: number; lon: number; n: number };

// ------------------------------------------------------------------ helpers
type QueryValue = string | number | boolean | null | undefined | (string | number)[];

/** "/api/x" + query string; arrays become repeated keys (?levels=A&levels=B), empty values are dropped. */
export function apiPath(path: string, params: Record<string, QueryValue> = {}): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === null || v === undefined || v === "") continue;
    if (Array.isArray(v)) v.forEach((x) => q.append(k, String(x)));
    else q.append(k, String(v));
  }
  const s = q.toString();
  return `/api${path}${s ? `?${s}` : ""}`;
}

async function errorText(r: Response): Promise<string> {
  try {
    const j = await r.json();
    if (typeof j.detail === "string") return j.detail;
    if (Array.isArray(j.detail)) return j.detail.map((d: { msg: string }) => d.msg).join("; ");
  } catch {
    /* not JSON */
  }
  return `${r.status} ${r.statusText}`;
}

export async function getJSON<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, init);
  if (!r.ok) throw new Error(await errorText(r));
  return r.json() as Promise<T>;
}

export async function postJSON<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  return getJSON<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}

/**
 * Fetch a GET endpoint whenever `path` changes (null = do not fetch). The previous data stays visible
 * while the next answer loads, so maps and charts do not flash empty between two filter changes.
 */
export function useApi<T>(path: string | null) {
  const [res, setRes] = useState<{ path: string | null; data?: T; error?: string }>({ path: null });

  useEffect(() => {
    if (!path) return;
    const ctrl = new AbortController();
    getJSON<T>(path, { signal: ctrl.signal })
      .then((data) => setRes({ path, data }))
      .catch((e: Error) => {
        if (!ctrl.signal.aborted) setRes((r) => ({ path, data: r.data, error: e.message }));
      });
    return () => ctrl.abort();
  }, [path]);

  return {
    data: res.data,
    error: res.path === path ? res.error : undefined,
    loading: path !== null && res.path !== path,
  };
}
