"use client";

import { createContext, useContext } from "react";
import { type Meta, useApi } from "./api";

const MetaContext = createContext<{ meta?: Meta; error?: string }>({});

/** Loads /api/meta once for the whole site: labels, filter options, headline counts. */
export function MetaProvider({ children }: { children: React.ReactNode }) {
  const { data, error } = useApi<Meta>("/api/meta");
  return <MetaContext.Provider value={{ meta: data, error }}>{children}</MetaContext.Provider>;
}

export const useMeta = () => useContext(MetaContext);

export function label(table: Record<string, string> | undefined, code: number | null | undefined): string {
  if (code === null || code === undefined) return "Unknown";
  return table?.[String(code)] ?? `Code ${code}`;
}
