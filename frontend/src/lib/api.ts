// Thin client for the local AnimeVerse API. The frontend only ever talks to its own backend (same origin);
// it never calls external providers and never holds credentials.
import type {
  Collection,
  EntityBundle,
  Featured,
  Health,
  LibraryItem,
  LlmStatus,
  PersonPage,
  RelationGraph,
  Report,
  SearchResponse,
  SourceInfo,
} from "./types.ts";

export const API_BASE = "/api/v1";

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;
  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
  /** True when the server could not be reached at all (backend stopped, offline). */
  get isNetwork(): boolean {
    return this.status === 0;
  }
}

type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

let fetchImpl: FetchLike = (input, init) => fetch(input, init);

/** Test hook: replace fetch. */
export function setFetch(f: FetchLike): void {
  fetchImpl = f;
}

/** Default time limit for a request. The backend caps each source at about 10 s, so this only fires if the
 *  server itself stops responding. Reports get longer because an AI model may be writing them. */
export const DEFAULT_TIMEOUT_MS = 45_000;
export const REPORT_TIMEOUT_MS = 180_000;

export async function request<T>(path: string, init: RequestInit = {}, timeoutMs = DEFAULT_TIMEOUT_MS): Promise<T> {
  const method = (init.method || "GET").toUpperCase();
  const headers: Record<string, string> = { Accept: "application/json", ...(init.headers as Record<string, string>) };
  if (method !== "GET") {
    headers["X-AnimeVerse-Client"] = "web"; // required by the backend's CSRF guard
    if (init.body !== undefined) headers["Content-Type"] = "application/json";
  }
  let res: Response;
  const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
  let timedOut = false;
  const timer = ctrl
    ? setTimeout(() => {
        timedOut = true;
        ctrl.abort();
      }, timeoutMs)
    : null;
  try {
    res = await fetchImpl(API_BASE + path, { ...init, method, headers, signal: ctrl?.signal });
  } catch {
    if (timedOut)
      throw new ApiError(
        408,
        "timeout",
        `No answer after ${Math.round(timeoutMs / 1000)} seconds. The data sources may be slow right now; try again.`,
      );
    throw new ApiError(0, "network", "The AnimeVerse server is not reachable. Check that it is still running.");
  } finally {
    if (timer) clearTimeout(timer);
  }
  if (res.status === 204) return undefined as T;
  let body: unknown = null;
  const text = await res.text();
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = null;
    }
  }
  if (!res.ok) {
    const err = (body as { error?: { code?: string; message?: string; details?: unknown } } | null)?.error;
    throw new ApiError(
      res.status,
      err?.code || "http_error",
      err?.message || `The server answered with HTTP ${res.status}.`,
      err?.details,
    );
  }
  return body as T;
}

const q = (params: Record<string, string | number | undefined>) =>
  Object.entries(params)
    .filter(([, v]) => v !== undefined && v !== "")
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`)
    .join("&");

const enc = encodeURIComponent;

export const api = {
  health: () => request<Health>("/health"),
  sources: () =>
    request<{ sources: SourceInfo[]; llm: LlmStatus; states_legend: Record<string, string> }>("/sources"),
  checkSource: (id: string) =>
    request<{ source: string; state: string; detail: string | null; checked_at: string; latency_ms: number | null }>(
      `/sources/${enc(id)}/check`,
      { method: "POST" },
    ),
  setSourceEnabled: (id: string, enabled: boolean) =>
    request<SourceInfo>(`/sources/${enc(id)}`, { method: "PATCH", body: JSON.stringify({ enabled }) }),
  llmStatus: (check = false) => request<LlmStatus>(`/llm/status${check ? "?check=1" : ""}`),
  search: (query: string, type = "all", opts: { record?: boolean; limit?: number; fast?: boolean } = {}) =>
    request<SearchResponse>(
      `/search?${q({
        q: query,
        type,
        limit: opts.limit,
        record: opts.record === false ? "0" : undefined,
        fast: opts.fast ? "1" : undefined,
      })}`,
      {},
      opts.fast ? 12_000 : DEFAULT_TIMEOUT_MS,
    ),
  history: () => request<{ history: { query: string; filter: string; last: string }[] }>("/search/history"),
  clearHistory: () => request<{ deleted: number }>("/search/history", { method: "DELETE" }),
  featured: () => request<Featured>("/featured"),
  recent: () =>
    request<{
      items: { ref: string; title: string; content_type: string; viewed_at: string; cover_url: string | null }[];
    }>("/recent"),
  stats: () => request<{ counts: Record<string, number>; database_path: string; providers: Record<string, string> }>("/stats"),
  clearCache: () => request<{ deleted: number }>("/cache", { method: "DELETE" }),
  entity: (ref: string) => request<EntityBundle>(`/entities/${enc(ref)}`),
  relations: (ref: string, depth: 1 | 2 = 1) => request<RelationGraph>(`/entities/${enc(ref)}/relations?depth=${depth}`),
  person: (ref: string) => request<PersonPage>(`/people/${enc(ref)}`),
  createReport: (entity_ref: string, depth: "quick" | "deep", spoiler_mode: "safe" | "full", refresh = false) =>
    request<Report>(
      "/reports",
      { method: "POST", body: JSON.stringify({ entity_ref, depth, spoiler_mode, refresh }) },
      REPORT_TIMEOUT_MS,
    ),
  report: (id: string) => request<Report>(`/reports/${enc(id)}`),
  library: () => request<{ items: LibraryItem[]; collections: Collection[] }>("/library"),
  libraryByRef: (ref: string) => request<{ item: LibraryItem | null }>(`/library/by-ref?${q({ ref })}`),
  addToLibrary: (item: {
    entity_ref: string;
    title: string;
    content_type?: string | null;
    media_type?: string | null;
    cover_url?: string | null;
    favorite?: boolean;
    list_name?: string | null;
    status?: string | null;
    notes?: string;
  }) => request<LibraryItem>("/library", { method: "POST", body: JSON.stringify(item) }),
  patchLibrary: (
    id: number,
    patch: { favorite?: boolean; list_name?: string; status?: string; notes?: string },
  ) => request<LibraryItem>(`/library/${id}`, { method: "PATCH", body: JSON.stringify(patch) }),
  deleteLibrary: (id: number) => request<void>(`/library/${id}`, { method: "DELETE" }),
  clearLibrary: () => request<{ deleted: number }>("/library/clear", { method: "POST" }),
  createCollection: (name: string, description = "") =>
    request<Collection>("/collections", { method: "POST", body: JSON.stringify({ name, description }) }),
  deleteCollection: (id: number) => request<void>(`/collections/${id}`, { method: "DELETE" }),
  addToCollection: (collectionId: number, itemId: number) =>
    request<{ ok: boolean }>(`/collections/${collectionId}/items`, {
      method: "POST",
      body: JSON.stringify({ item_id: itemId }),
    }),
  removeFromCollection: (collectionId: number, itemId: number) =>
    request<void>(`/collections/${collectionId}/items/${itemId}`, { method: "DELETE" }),
};
