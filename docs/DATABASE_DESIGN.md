# Database design

SQLite file `data/animeverse.sqlite3` (WAL mode, foreign keys on). Schema in
`backend/src/animeverse/db/migrations/0001_initial.sql`; runner in `backend/src/animeverse/db/database.py`.

## Layers

| Layer | Tables | Notes |
|---|---|---|
| Raw provider data | `raw_payloads` | Exact JSON as received, SHA-256, size-capped. Kept separate from normalised data |
| Normalised source records | `source_records` | One per provider record (`ref`), normalised JSON, link to the raw payload |
| Entities | `entities`, `entity_sources`, `alt_titles` | One work/person/studio; `entity_sources` lists each provider ref with `link_method` (`primary`, `cross_id`, `title_match`) and confidence. Unique per provider ID |
| People & organisations | `people`, `organizations`, `credits` | Credits are per entity and per provider with role text as given |
| Relationships | `entity_relations` | Provider-declared relations (ADAPTATION, SOURCE, SEQUEL…), unique per (from, to, relation, provider) |
| Field-level evidence | `field_observations` | normalised value, original value, provider, source ref + URL, retrieved_at, source_updated_at, extraction method, status (`selected`/`agrees`/`conflicts`/`ignored_null`), conflict note |
| Cache | `api_cache` | Provider responses with `expires_at` (TTL per provider: AniList 6 h, Jikan 24 h, Kitsu 12 h, MangaDex 6 h, Wikipedia 24 h). Expired rows are purged at start-up |
| Reports | `reports` | Validated report JSON with depth, spoiler mode, provider/model, status |
| User data | `library_items`, `collections`, `collection_items`, `search_history` | Local only; never sent to providers |
| Operations | `settings` (source toggles), `source_health`, `schema_migrations` | |

## Constraints and indexes

Unique: `entity_sources(provider, provider_id, ref)`, `alt_titles(entity_id, title, provider)`,
`raw_payloads(ref, sha256)`, `field_observations(entity_id, field, source_ref)`, `library_items(entity_ref)`,
`collections(name)`, composite PK on `collection_items`. CHECK constraints on enumerations (kind, confidence,
status, depth, spoiler_mode, list_name, library status). Indexes on entity kind, entity_sources.entity_id,
alt_titles.normalized, raw_payloads.ref, credits.target_ref, field_observations.entity_id, api_cache.expires_at,
reports(entity_ref, depth, spoiler_mode).

## Migrations and safety

- Migrations are numbered `.sql` files applied in order inside a transaction and recorded in `schema_migrations`.
- Before applying a migration to an **existing** database, the file is copied to
  `animeverse.backup-<UTC timestamp>.sqlite3`. Migrations never drop user tables.
- Tests always use temporary databases (`:memory:` or a temp folder). The sample-data server refuses to use
  the real `data/` folder.

## Retention

- Cached API responses expire per provider TTL. AniList's terms forbid using it as a data store, so the cache is
  short-lived and can be cleared from **Library → Your data → Clear cached source data**.
- Raw payloads are capped in size. Library, notes, collections and history stay until the user deletes them
  (Library page) or deletes the database file.
- MangaDex chapter content and images are never stored.
