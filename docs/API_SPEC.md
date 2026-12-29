# API specification (v1)

Base URL: `http://127.0.0.1:8000/api/v1`. JSON in and out. A machine-readable OpenAPI 3.1 document is served at
`GET /api/v1/openapi.json` (generated from the same Pydantic models the handlers validate with).
Implementation: `backend/src/animeverse/api/app.py`.

## Conventions

- **References** identify records as `provider:kind:id`, e.g. `anilist:manga:30002`, `jikan:anime:33`,
  `anilist:person:96879`, `anilist:studio:73`, `mangadex:manga:<uuid>`. Invalid references → `400 invalid_reference`.
- **Errors** always have this shape (no stack traces are ever returned):
  ```json
  { "error": { "code": "not_found", "message": "Entity not found", "details": null } }
  ```
  Codes: `invalid_request` (422, with field details), `invalid_json`, `invalid_reference`, `invalid_id` (400),
  `missing_client_header`, `origin_not_allowed` (403), `not_found`, `not_loaded`, `unknown_source` (404),
  `source_disabled`, `conflict` (409), `payload_too_large` (413), `host_not_allowed` (421),
  `source_unavailable` (502/503/504 when the only needed provider fails), `internal_error` (500).
- **Mutations** (`POST`/`PATCH`/`DELETE`) require the header `X-AnimeVerse-Client: web`. If an `Origin` header is
  present it must be the app's own origin or an allowed dev origin. This protects the local library from
  cross-site requests.
- **Host header** must be `127.0.0.1:<port>` or `localhost:<port>` (DNS-rebinding protection).
- Responses to `/api/*` carry `Cache-Control: no-store`.

## Endpoints

| Method | Path | Purpose | Notes |
|---|---|---|---|
| GET | `/health` | App, database, MCP and LLM status | No secrets; `settings` is the public subset |
| GET | `/openapi.json` | OpenAPI document | |
| GET | `/sources` | Source registry with evidence-based health state | States: `connected_verified`, `configured_not_verified`, `temporarily_unavailable`, `missing_credentials`, `disabled`, `not_implemented`; `simulated: true` outside live mode |
| POST | `/sources/{source}/check` | Run a live health check now | Records the result |
| PATCH | `/sources/{source}` | `{"enabled": bool}` | anilist, jikan, kitsu, mangadex, wikipedia |
| GET | `/llm/status` | AI provider status; `?check=1` sends a tiny live request | |
| GET | `/search?q=&type=&limit=&record=` | Multi-source search | `q` 1–200 chars; `type` ∈ all, anime, manga, manhwa, manhua, webtoon, light_novel, web_novel, character, person, studio; `limit` 1–30 (default 12); `record=0` skips history. Returns `results`, `ambiguous`, `ambiguity_note`, `provider_status[]`, `took_ms` |
| GET | `/search/history` | Recent searches | |
| DELETE | `/search/history` | Clear search history | |
| GET | `/featured` | AniList trending anime and manga | Empty state with `note` when AniList is off or down |
| GET | `/recent` | Recently opened titles | |
| GET | `/stats` | Row counts per table | |
| DELETE | `/cache` | Clear cached provider responses | |
| GET | `/entities/{ref}` | Full title bundle | Reconciled `fields` with per-field provenance, `observations` and `conflict`; synopses per source; staff; organisations; characters; adaptations; related; scores; Wikipedia match; timeline; `provider_status`; `missing_fields`; `confidence`; `last_checked`; `library` |
| GET | `/entities/{ref}/relations?depth=1\|2` | Relationship graph (nodes, edges) | Edges are provider-declared only |
| GET | `/entities/{ref}/evidence` | Stored field observations | 404 `not_loaded` until the entity was opened |
| GET | `/people/{ref}` | Person / studio page | |
| POST | `/reports` | Create (or return cached) report | Body `{"entity_ref", "depth": "quick"\|"deep", "spoiler_mode": "safe"\|"full", "refresh": bool}` → 201 with the validated report |
| GET | `/reports/{id}` | Fetch a stored report | `id` = `r_<hex>` |
| GET | `/library` | Items and collections | |
| GET | `/library/by-ref?ref=` | Library entry for one title | |
| POST | `/library` | Add or update an item | `{"entity_ref","title","content_type?","media_type?","cover_url?","favorite?","list_name?","status?","notes?"}` |
| PATCH | `/library/{id}` | Change favourite, list (`reading`/`watching`/`none`), status (`planned`/`current`/`completed`/`on_hold`/`dropped`/`none`), notes | |
| DELETE | `/library/{id}` | Remove an item | 204 |
| POST | `/library/clear` | Delete all library items, collections and search history | |
| POST | `/collections` | `{"name","description?"}` | 409 on duplicate name |
| DELETE | `/collections/{id}` | Delete a collection | 204 |
| POST | `/collections/{id}/items` | `{"item_id"}` | |
| DELETE | `/collections/{id}/items/{item_id}` | Remove from collection | 204 |

Everything else under `/api/v1/` → `404 not_found`. Any other path serves the single-page app (`frontend/dist`).

## Report object (summary)

`id, entity_ref, title, depth, spoiler_mode, spoiler_label, status ("complete" | "excerpts_only" | "rejected"),
ai_generated, provider, model, demo, scope_statement, summary, sections[{heading, paragraphs[{text, citations[],
kind: "fact" | "interpretation"}]}], themes[], insufficient_evidence[], metadata (from reconciled evidence, never
from the LLM), evidence[{id: "E1"…, provider, title, url, retrieved_at, spoiler_risk, excerpt, cited}],
warnings[], tool_trace[], confidence, retrieved_at, generated_at`.

Every citation ID in `sections` must exist in `evidence`; otherwise the report is repaired once or rejected.

## Deviation from the suggested framework

The original plan preferred FastAPI. FastAPI could not be installed in the first (offline) development environment, so the API
uses Starlette (the framework FastAPI is built on) with Pydantic v2 validation and a generated OpenAPI document.
See DECISION_LOG D-004 for the reason and how to reverse it.
