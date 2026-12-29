// Per-browser UI conveniences (theme, default summary depth and spoiler mode). Library data is NOT stored
// here — it lives in the backend's SQLite database. All storage access is guarded: it can be unavailable.
import { useCallback, useEffect, useState } from "react";

const PREFIX = "animeverse.";

export function readPref<T extends string>(key: string, allowed: readonly T[], fallback: T): T {
  try {
    const v = globalThis.localStorage?.getItem(PREFIX + key);
    return v && (allowed as readonly string[]).includes(v) ? (v as T) : fallback;
  } catch {
    return fallback;
  }
}

export function writePref(key: string, value: string | null): void {
  try {
    if (value === null) globalThis.localStorage?.removeItem(PREFIX + key);
    else globalThis.localStorage?.setItem(PREFIX + key, value);
  } catch {
    /* storage unavailable — preference lasts for this page only */
  }
}

const listeners = new Map<string, Set<(v: string) => void>>();

/** A preference shared by every component that uses the same key. */
export function usePref<T extends string>(key: string, allowed: readonly T[], fallback: T): [T, (v: T) => void] {
  const [value, setValue] = useState<T>(() => readPref(key, allowed, fallback));
  useEffect(() => {
    const set = listeners.get(key) ?? new Set();
    const fn = (v: string) => setValue(v as T);
    set.add(fn);
    listeners.set(key, set);
    return () => {
      set.delete(fn);
    };
  }, [key]);
  const update = useCallback(
    (v: T) => {
      writePref(key, v);
      listeners.get(key)?.forEach((fn) => fn(v));
    },
    [key],
  );
  return [value, update];
}

export const DEPTHS = ["quick", "deep"] as const;
export const SPOILERS = ["safe", "full"] as const;
export const THEMES = ["system", "light", "dark"] as const;
export type Depth = (typeof DEPTHS)[number];
export type SpoilerMode = (typeof SPOILERS)[number];
export type Theme = (typeof THEMES)[number];

export function applyTheme(theme: Theme): void {
  const root = globalThis.document?.documentElement;
  if (!root) return;
  if (theme === "system") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", theme);
}
