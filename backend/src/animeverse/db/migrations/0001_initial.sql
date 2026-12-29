-- 0001: initial schema. Raw provider payloads are kept separate from normalised data.

CREATE TABLE IF NOT EXISTS entities (
    id              TEXT PRIMARY KEY,               -- e_<hex>
    kind            TEXT NOT NULL CHECK (kind IN ('work','person','studio','character')),
    media_type      TEXT,                           -- anime | manga for works
    preferred_title TEXT NOT NULL,
    content_type    TEXT,
    primary_ref     TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_entities_kind ON entities(kind);

CREATE TABLE IF NOT EXISTS entity_sources (
    ref          TEXT PRIMARY KEY,                  -- provider:kind:id (stable provider identifier)
    entity_id    TEXT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    provider     TEXT NOT NULL,
    provider_id  TEXT NOT NULL,
    link_method  TEXT NOT NULL,                     -- primary | cross_id | title_match
    confidence   TEXT NOT NULL CHECK (confidence IN ('high','medium','low')),
    created_at   TEXT NOT NULL,
    UNIQUE (provider, provider_id, ref)
);
CREATE INDEX IF NOT EXISTS ix_entity_sources_entity ON entity_sources(entity_id);

CREATE TABLE IF NOT EXISTS alt_titles (
    entity_id  TEXT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    title      TEXT NOT NULL,
    normalized TEXT NOT NULL,
    language   TEXT,
    provider   TEXT NOT NULL,
    UNIQUE (entity_id, title, provider)
);
CREATE INDEX IF NOT EXISTS ix_alt_titles_norm ON alt_titles(normalized);

CREATE TABLE IF NOT EXISTS raw_payloads (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    provider     TEXT NOT NULL,
    ref          TEXT NOT NULL,
    sha256       TEXT NOT NULL,
    size_bytes   INTEGER NOT NULL,
    payload      TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    UNIQUE (ref, sha256)
);
CREATE INDEX IF NOT EXISTS ix_raw_payloads_ref ON raw_payloads(ref);

CREATE TABLE IF NOT EXISTS source_records (
    ref          TEXT PRIMARY KEY,
    entity_id    TEXT REFERENCES entities(id) ON DELETE SET NULL,
    provider     TEXT NOT NULL,
    kind         TEXT NOT NULL,
    detail_level TEXT NOT NULL,
    record_json  TEXT NOT NULL,
    raw_payload_id INTEGER REFERENCES raw_payloads(id) ON DELETE SET NULL,
    retrieved_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS people (
    ref         TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    native_name TEXT,
    provider    TEXT NOT NULL,
    url         TEXT,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS organizations (
    ref        TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    provider   TEXT NOT NULL,
    url        TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS credits (
    entity_id   TEXT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    target_ref  TEXT NOT NULL,                       -- people.ref or organizations.ref
    target_kind TEXT NOT NULL CHECK (target_kind IN ('person','organization')),
    role        TEXT NOT NULL,
    provider    TEXT NOT NULL,
    UNIQUE (entity_id, target_ref, role, provider)
);
CREATE INDEX IF NOT EXISTS ix_credits_target ON credits(target_ref);

CREATE TABLE IF NOT EXISTS entity_relations (
    from_entity_id TEXT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    to_ref         TEXT NOT NULL,
    relation       TEXT NOT NULL,                    -- ADAPTATION, SOURCE, SEQUEL, ...
    to_title       TEXT NOT NULL,
    to_media_type  TEXT,
    to_format      TEXT,
    provider       TEXT NOT NULL,
    UNIQUE (from_entity_id, to_ref, relation, provider)
);

CREATE TABLE IF NOT EXISTS field_observations (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_id        TEXT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    field            TEXT NOT NULL,
    normalized_value TEXT,                           -- JSON
    original_value   TEXT,                           -- JSON, exactly as the provider sent it
    provider         TEXT NOT NULL,
    source_ref       TEXT NOT NULL,
    source_url       TEXT,
    retrieved_at     TEXT NOT NULL,
    source_updated_at TEXT,
    extraction_method TEXT NOT NULL,                 -- api_field | derived | text_match
    status           TEXT NOT NULL CHECK (status IN ('selected','agrees','conflicts','ignored_null')),
    conflict_note    TEXT,
    UNIQUE (entity_id, field, source_ref)
);
CREATE INDEX IF NOT EXISTS ix_obs_entity ON field_observations(entity_id);

CREATE TABLE IF NOT EXISTS api_cache (
    cache_key    TEXT PRIMARY KEY,
    provider     TEXT NOT NULL,
    url          TEXT NOT NULL,
    status_code  INTEGER NOT NULL,
    body         TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    expires_at   REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_api_cache_expires ON api_cache(expires_at);

CREATE TABLE IF NOT EXISTS reports (
    id            TEXT PRIMARY KEY,
    entity_id     TEXT REFERENCES entities(id) ON DELETE SET NULL,
    entity_ref    TEXT NOT NULL,
    depth         TEXT NOT NULL CHECK (depth IN ('quick','deep')),
    spoiler_mode  TEXT NOT NULL CHECK (spoiler_mode IN ('safe','full')),
    provider      TEXT NOT NULL,
    model         TEXT,
    status        TEXT NOT NULL,
    report_json   TEXT NOT NULL,
    created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_reports_ref ON reports(entity_ref, depth, spoiler_mode);

CREATE TABLE IF NOT EXISTS search_history (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    query      TEXT NOT NULL,
    filter     TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS library_items (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_ref   TEXT NOT NULL UNIQUE,
    title        TEXT NOT NULL,
    content_type TEXT,
    media_type   TEXT,
    cover_url    TEXT,
    favorite     INTEGER NOT NULL DEFAULT 0 CHECK (favorite IN (0,1)),
    list_name    TEXT CHECK (list_name IN ('reading','watching') OR list_name IS NULL),
    status       TEXT CHECK (status IN ('planned','current','completed','on_hold','dropped') OR status IS NULL),
    notes        TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS collections (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS collection_items (
    collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
    library_item_id INTEGER NOT NULL REFERENCES library_items(id) ON DELETE CASCADE,
    added_at      TEXT NOT NULL,
    PRIMARY KEY (collection_id, library_item_id)
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_health (
    provider    TEXT PRIMARY KEY,
    state       TEXT NOT NULL,
    detail      TEXT,
    checked_at  TEXT NOT NULL,
    latency_ms  INTEGER
);
