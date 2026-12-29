// Types mirror the JSON returned by the Python API (backend/src/animeverse). Optional fields may be null.

export type ProviderId = "anilist" | "jikan" | "kitsu" | "mangadex" | "wikipedia" | string;

export interface SourceLink {
  provider: ProviderId;
  provider_name: string;
  ref: string;
  url: string;
  retrieved_at?: string;
  detail_level?: string;
  link_method?: string;
}

export interface ProviderError {
  provider: string;
  kind: string;
  message: string;
}

export interface ProviderStatus {
  provider: ProviderId;
  status: "ok" | "error" | "skipped" | "no_match" | "disabled" | string;
  count?: number;
  role?: string;
  error?: ProviderError;
}

export interface WorkResult {
  ref: string;
  title: string;
  original_title: string | null;
  romaji_title: string | null;
  alternative_titles: string[];
  media_type: "anime" | "manga";
  content_type: string;
  content_label: string;
  is_anime: boolean;
  format: string | null;
  country: string | null;
  year: number | null;
  status: string;
  description: string | null;
  cover_url: string | null;
  episodes: number | null;
  chapters: number | null;
  sources: SourceLink[];
  similarity: number;
  score?: number;
}

export interface PersonResult {
  ref: string;
  title: string;
  original_title: string | null;
  alternative_titles: string[];
  kind: "person" | "studio" | "character";
  image: string | null;
  occupations: string[];
  is_animation_studio: boolean | null;
  known_for: { title: string; ref?: string | null; role?: string | null }[] | string[];
  sources: SourceLink[];
  similarity: number;
}

export interface SearchResponse {
  kind: "works" | "person" | "studio" | "character" | string;
  results: (WorkResult | PersonResult)[];
  ambiguous: boolean;
  ambiguity_note: string | null;
  provider_status: ProviderStatus[];
  took_ms: number;
  query: string;
  filter: string;
}

export interface Observation {
  provider: ProviderId;
  source_ref: string;
  source_url: string;
  value: unknown;
  original: unknown;
  display: string | null;
  retrieved_at: string;
  status: "selected" | "agrees" | "conflicts" | "ignored_null" | string;
}

export interface Field {
  field: string;
  value: unknown;
  display: string | null;
  provider: ProviderId | null;
  source_url: string | null;
  source_ref: string | null;
  retrieved_at: string | null;
  conflict: boolean;
  note: string | null;
  observations: Observation[];
}

export interface PersonCredit {
  ref: string | null;
  name: string;
  native_name: string | null;
  role: string;
  url: string | null;
  provider: ProviderId;
}

export interface OrgCredit {
  ref: string | null;
  name: string;
  role: string;
  is_main: boolean;
  url: string | null;
  provider: ProviderId;
}

export interface RelationEdge {
  relation: string;
  target_ref: string | null;
  target_title: string;
  target_media_type: string | null;
  target_format: string | null;
  target_year: number | null;
  target_status: string | null;
  target_cover: string | null;
  url: string | null;
  provider: ProviderId;
}

export interface CharacterRef {
  ref: string | null;
  name: string;
  native_name: string | null;
  role: string | null;
  image: string | null;
  url: string | null;
  voice_actors: PersonCredit[];
  provider: ProviderId;
}

export interface Score {
  label: string;
  value: number;
  scale: number;
  votes: number | null;
  provider: ProviderId;
}

export interface WikipediaMatch {
  ref?: string;
  title: string;
  pageid?: number;
  url: string;
  extract: string;
  confidence: "high" | "medium" | "low" | string;
  match_reason: string;
  retrieved_at: string;
  license: string;
}

export interface TimelineEntry {
  date: string;
  label: string;
  title: string;
  ref: string | null;
  provider: ProviderId;
  url: string | null;
  is_self: boolean;
}

export interface Synopsis {
  provider: ProviderId;
  provider_name: string;
  text: string;
  url: string;
  retrieved_at: string;
}

export interface LibraryItem {
  id: number;
  entity_ref: string;
  title: string;
  content_type: string | null;
  media_type: "anime" | "manga" | null;
  cover_url: string | null;
  favorite: boolean;
  list_name: "reading" | "watching" | null;
  status: "planned" | "current" | "completed" | "on_hold" | "dropped" | null;
  notes: string;
  created_at: string;
  updated_at: string;
  collections: number[];
}

export interface Collection {
  id: number;
  name: string;
  description: string;
  created_at?: string;
  item_ids: number[];
}

export interface EntityBundle {
  entity_id: string;
  ref: string;
  media_type: "anime" | "manga";
  content_type: string;
  content_label: string;
  titles: { preferred: string; english: string | null; romaji: string | null; native: string | null; alternatives: string[] };
  cover_url: string | null;
  banner_url: string | null;
  fields: Record<string, Field>;
  synopses: Synopsis[];
  background: Synopsis[];
  genres: string[];
  tags: { name: string; is_spoiler: boolean; provider: ProviderId }[];
  staff: PersonCredit[];
  organizations: OrgCredit[];
  characters: CharacterRef[];
  adaptations: RelationEdge[];
  related: RelationEdge[];
  scores: Score[];
  next_episode: { episode?: number; airing_at?: number | string } | null;
  external_links: { site?: string; url?: string; type?: string }[];
  wikipedia: WikipediaMatch | null;
  timeline: TimelineEntry[];
  sources: SourceLink[];
  provider_status: ProviderStatus[];
  missing_fields: string[];
  confidence: { level: string; reasons: string[]; conflicts: string[] };
  last_checked: string;
  generated_at: string;
  is_adult: boolean;
  library: LibraryItem | null;
}

export interface Paragraph {
  text: string;
  citations: string[];
  kind: "fact" | "interpretation";
}

export interface Evidence {
  id: string;
  provider: ProviderId;
  provider_name: string;
  kind: string;
  title: string;
  url: string;
  retrieved_at: string;
  spoiler_risk: string;
  section: string | null;
  excerpt: string;
  cited: boolean;
}

export interface MetaValue {
  value: unknown;
  provider?: ProviderId;
  url?: string;
  conflict?: boolean;
  note?: string | null;
}

export interface Report {
  id: string;
  entity_ref: string;
  entity_id: string | null;
  title: string;
  depth: "quick" | "deep";
  spoiler_mode: "safe" | "full";
  spoiler_label: string;
  status: "complete" | "excerpts_only" | "rejected";
  ai_generated: boolean;
  provider: string;
  model: string | null;
  demo: boolean;
  scope_statement: string;
  summary: string | null;
  sections: { heading: string; paragraphs: Paragraph[] }[];
  themes: string[];
  insufficient_evidence: string[];
  metadata: Record<string, unknown>;
  evidence: Evidence[];
  warnings: string[];
  tool_trace: { step: string; tool?: string; ok?: boolean; detail?: string }[];
  confidence: { level?: string; reasons?: string[]; conflicts?: string[] };
  retrieved_at: string | null;
  generated_at: string;
}

export interface PersonPage {
  provider: ProviderId;
  provider_id: string;
  kind: "person" | "studio" | "character";
  ref: string;
  url: string;
  name: string;
  native_name: string | null;
  alternative_names: string[];
  description: string | null;
  image: string | null;
  occupations: string[];
  birth_date: { year: number | null; month: number | null; day: number | null };
  home_town: string | null;
  is_animation_studio: boolean | null;
  works: RelationEdge[];
  voice_roles: RelationEdge[];
  retrieved_at: string;
  provider_name: string;
  wikipedia: WikipediaMatch | null;
  provider_status: ProviderStatus[];
  generated_at: string;
  description_note: string | null;
}

export interface RelationGraph {
  root: string;
  nodes: { ref: string; title: string; media_type: string; format: string | null; year: number | string | null; root: boolean }[];
  edges: { from: string; to: string; relation: string; provider: ProviderId }[];
  note: string;
}

export type SourceState =
  | "connected_verified"
  | "configured_not_verified"
  | "temporarily_unavailable"
  | "missing_credentials"
  | "disabled"
  | "not_implemented";

export interface SourceInfo {
  id: string;
  name: string;
  kind: string;
  base_url: string | null;
  auth: string;
  capabilities: Record<string, unknown>;
  rate_limit: string | null;
  attribution: string;
  policy_url: string | null;
  notes: string[];
  official: boolean;
  enabled: boolean;
  state: SourceState;
  detail: string | null;
  checked_at: string | null;
  latency_ms: number | null;
}

export interface LlmStatus {
  provider: string;
  model: string | null;
  available: boolean;
  state: string;
  detail: string | null;
}

export interface Health {
  status: string;
  app: string;
  version: string;
  mode: "live" | "fixture" | "test" | string;
  database: { ok: boolean; migrations_applied: string[] };
  wikipedia_mcp: { running: boolean; last_error: string | null };
  llm: LlmStatus;
  settings: Record<string, unknown>;
}

export interface FeaturedItem {
  ref: string;
  title: string;
  cover_url: string | null;
  content_label: string;
  year: number | null;
  status: string;
}

export interface Featured {
  source: string;
  provider: string;
  anime: FeaturedItem[];
  manga: FeaturedItem[];
  available: boolean;
  note: string | null;
}
