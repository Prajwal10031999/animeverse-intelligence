// Display helpers. They never invent values: missing input produces null so callers can show "Unknown".

export const PROVIDER_NAMES: Record<string, string> = {
  anilist: "AniList",
  jikan: "MyAnimeList (via Jikan)",
  kitsu: "Kitsu",
  mangadex: "MangaDex",
  wikipedia: "Wikipedia",
  official: "Official sources",
  demo: "Demo mode",
  anthropic: "Anthropic",
  ollama: "Ollama",
};

export const providerName = (p: string | null | undefined): string => (p ? PROVIDER_NAMES[p] ?? p : "Unknown source");

export const STATUS_LABELS: Record<string, string> = {
  announced: "Announced",
  releasing: "Releasing",
  completed: "Completed",
  hiatus: "On hiatus",
  cancelled: "Cancelled",
  unknown: "Status unknown",
  // provider raw values seen in relation edges
  FINISHED: "Completed",
  RELEASING: "Releasing",
  NOT_YET_RELEASED: "Announced",
  CANCELLED: "Cancelled",
  HIATUS: "On hiatus",
};

export const statusLabel = (s: string | null | undefined): string => (s ? STATUS_LABELS[s] ?? s : "Status unknown");

export const RELATION_LABELS: Record<string, string> = {
  ADAPTATION: "Adaptation",
  SOURCE: "Source material",
  SEQUEL: "Sequel",
  PREQUEL: "Prequel",
  SIDE_STORY: "Side story",
  SPIN_OFF: "Spin-off",
  ALTERNATIVE: "Alternative version",
  PARENT: "Parent story",
  SUMMARY: "Summary",
  CHARACTER: "Shares characters",
  COMPILATION: "Compilation",
  CONTAINS: "Contains",
  OTHER: "Other",
};

export const relationLabel = (r: string): string =>
  RELATION_LABELS[r] ?? r.toLowerCase().replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "1989-08-25" → "25 Aug 1989"; "1997" → "1997"; partial dates stay partial. */
export function formatFuzzyDate(iso: string | number | null | undefined): string | null {
  if (iso === null || iso === undefined || iso === "") return null;
  const s = String(iso);
  const m = s.match(/^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?/);
  if (!m) return s;
  const [, y, mo, d] = m;
  if (!mo) return y;
  const month = MONTHS[Number(mo) - 1];
  if (!month) return y;
  if (!d) return `${month} ${y}`;
  return `${Number(d)} ${month} ${y}`;
}

/** ISO timestamp → local readable time, e.g. "14 Oct 2026, 17:43". */
export function formatTimestamp(ts: string | null | undefined): string | null {
  if (!ts) return null;
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return null;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}, ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function formatScore(value: number, scale: number): string {
  if (scale === 10) return `${value.toFixed(2).replace(/\.?0+$/, "")} / 10`;
  if (scale === 100) return `${Math.round(value)} / 100`;
  return `${value} / ${scale}`;
}

export const COUNTRY_LABELS: Record<string, string> = {
  JP: "Japan",
  KR: "South Korea",
  CN: "China",
  TW: "Taiwan",
  US: "United States",
};

export const countryLabel = (c: string | null | undefined) => (c ? COUNTRY_LABELS[c] ?? c : null);

export const FIELD_LABELS: Record<string, string> = {
  english_title: "English title",
  romaji_title: "Romanised title",
  native_title: "Original title",
  content_type: "Type",
  format: "Format",
  country: "Country of origin",
  status: "Status",
  start_date: "Started",
  end_date: "Ended",
  season: "Season",
  episodes: "Episodes",
  episode_minutes: "Episode length",
  chapters: "Chapters",
  volumes: "Volumes",
  source_material: "Source material",
  demographic: "Demographic",
};

export const fieldLabel = (f: string) => FIELD_LABELS[f] ?? f.replace(/_/g, " ");

export const STAFF_ROLE_ORDER = [/original|story|art|author|creator|writer|illustrat/i, /director/i, /script|series composition|screenplay/i, /character design/i, /music/i];

export function roleRank(role: string): number {
  const i = STAFF_ROLE_ORDER.findIndex((re) => re.test(role));
  return i === -1 ? STAFF_ROLE_ORDER.length : i;
}

export const FILTERS: { id: string; label: string }[] = [
  { id: "all", label: "All" },
  { id: "anime", label: "Anime" },
  { id: "manga", label: "Manga" },
  { id: "manhwa", label: "Manhwa" },
  { id: "manhua", label: "Manhua" },
  { id: "webtoon", label: "Webtoon" },
  { id: "light_novel", label: "Light novel" },
  { id: "web_novel", label: "Web novel" },
  { id: "character", label: "Character" },
  { id: "person", label: "Person" },
  { id: "studio", label: "Studio" },
];

export const filterLabel = (id: string) => FILTERS.find((f) => f.id === id)?.label ?? id;

/** Strip characters that could break layout; React already escapes HTML so this is cosmetic only. */
export function plainText(s: string | null | undefined): string {
  return (s ?? "").replace(/\r\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim();
}

export function truncate(s: string | null | undefined, n: number): string {
  const t = plainText(s);
  if (t.length <= n) return t;
  const cut = t.slice(0, n);
  const sp = cut.lastIndexOf(" ");
  return `${(sp > n * 0.6 ? cut.slice(0, sp) : cut).trimEnd()}…`;
}

/** Only http(s) links are rendered as anchors; anything else is shown as text. */
export function safeHref(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const u = new URL(url);
    return u.protocol === "https:" || u.protocol === "http:" ? u.toString() : null;
  } catch {
    return null;
  }
}

export const LIST_LABELS = { reading: "Reading list", watching: "Watchlist" } as const;
export const PROGRESS_LABELS: Record<string, string> = {
  planned: "Planned",
  current: "In progress",
  completed: "Completed",
  on_hold: "On hold",
  dropped: "Dropped",
};
