# Architecture

## 1. Overview

```
React + TypeScript SPA  (frontend/, built by Vite → frontend/dist)
        │  HTTP/JSON  (same origin in normal use; Vite dev proxy in dev mode)
        ▼
Python backend  (backend/src/animeverse, Starlette + Uvicorn, 127.0.0.1:8000)
  ├─ api/            versioned REST API /api/v1, validation, errors, CORS, CSRF guard
  ├─ services/       search, entity, report, library, source-health services
  ├─ sources/        provider adapters + registry
  │    ├─ anilist.py    direct GraphQL adapter        → graphql.anilist.co
  │    ├─ jikan.py      direct REST adapter           → api.jikan.moe/v4 (unofficial MAL)
  │    ├─ kitsu.py      direct JSON:API adapter       → kitsu.io/api/edge
  │    ├─ mangadex.py   direct REST adapter           → api.mangadex.org
  │    ├─ wikipedia_mcp.py  MCP client (stdio) ─────► mcp_servers/wikipedia (our server) → MediaWiki API
  │    └─ official.py   extension point (status: not implemented)
  ├─ resolution/     normalisation, content-type classification, clustering, reconciliation
  ├─ evidence/       field observations, citation registry, confidence model
  ├─ llm/            provider abstraction: Anthropic (REST), Ollama (local), Demo, None
  ├─ agent/          bounded orchestrator, prompts, spoiler guard, report validation
  ├─ db/             SQLite, migrations, repositories
  └─ http.py         SafeHttpClient: host allow-list, timeouts, retries, Retry-After, size cap, rate limiter
```

## 2. Why MCP for Wikipedia but direct adapters for the others
- **Wikipedia via MCP**: required core deliverable; the tools (search, article, related pages, metadata) are reusable by any MCP client (Claude Desktop, MCP Inspector) as well as by our backend.
- **AniList, Jikan, Kitsu, MangaDex via direct adapters**: each is a simple public REST/GraphQL API used only by this backend. Wrapping them in MCP would add a process boundary and a protocol layer without a reuse benefit. The adapter interface (`search`, `get_entity`, `get_related_entities`, `health_check`) keeps a later MCP wrapper possible.

## 3. Request flows

### Search `GET /api/v1/search?q=…&type=…`
1. Validate input; record search history (local).
2. Source registry picks enabled providers that support the requested type.
3. Each provider is queried once (providers in parallel, never parallel requests to the same provider) through `SafeHttpClient` with cache, rate limit and timeout.
4. Results are normalised to `SourceRecord`s, classified (manga/manhwa/manhua/…), then clustered **only** on provider-declared cross IDs (AniList `idMal` ↔ Jikan `mal_id`, MangaDex `links.al/mal/kt`, Kitsu `mappings`). Equal titles alone never merge.
5. Clusters are ranked by title similarity; an ambiguity flag is raised when top candidates are distinct and close in score.
6. Response includes per-provider status (ok / error / skipped) so the UI can show partial outages.

### Entity `GET /api/v1/entities/{ref}`
`ref` = `provider:kind:id` (e.g. `anilist:manga:30002`). The service fetches the primary record, follows cross IDs to the other providers, asks the Wikipedia MCP server for a matching article (accepted only if the article text passes the medium/creator check), stores raw payloads and field observations, reconciles fields with the documented priority policy and returns a bundle with field-level citations and conflicts.

### Report `POST /api/v1/reports`
Bounded agent (max 6 tool calls, max 2 LLM generation attempts):
1. Plan: decide evidence needs from depth and spoiler mode.
2. Retrieve: entity bundle (cached) + Wikipedia article sections via MCP (`get_wikipedia_article`), optionally `get_related_pages`.
3. Filter evidence by spoiler mode (safe → synopsis/premise-level text only).
4. Generate with the configured LLM using a JSON schema; evidence is wrapped as untrusted data.
5. Validate: schema, citation IDs exist, spoiler screen (safe mode). Repair once, else reject.
6. Persist report with evidence list and timestamps.
Metadata (dates, staff, studios, counts) in reports comes from reconciled evidence, never from the LLM.

## 4. Data model (summary — see DATABASE_DESIGN.md)
`entities` ← `entity_sources` (provider refs, unique) · `source_records` (normalised JSON) · `raw_payloads` (size-capped) · `field_observations` (value, original value, source, URL, timestamps, method, status, conflict) · `api_cache` · `reports` · `library_items` · `collections` · `collection_items` · `search_history` · `settings` · `schema_migrations`.

## 5. Process model
- **Normal run**: one process. `python -m animeverse` serves the API and the built SPA (`frontend/dist`) on `http://127.0.0.1:8000`. It spawns the Wikipedia MCP server as a stdio child process supervised by `McpSupervisor` (restarts with back-off; marks the source unavailable while down).
- **Dev run**: backend on 8000 + `npm run dev` (Vite) on 5173 with `/api` proxied.

## 6. Cross-cutting concerns
- **Security**: loopback bind, CORS allow-list, mutation endpoints require `X-AnimeVerse-Client` header + same-origin `Origin`, outbound host allow-list, no redirects to non-allow-listed hosts, 5 MB response cap, CSP on served SPA, external text rendered as plain text, LLM content treated as untrusted. See SECURITY.md.
- **Observability**: structured logs to stderr / `data/logs`, never API keys or library contents.
- **Configuration**: environment variables / `.env` (see `.env.example`); runtime source toggles in the `settings` table.

## 7. Technology choices (details in DECISION_LOG.md)
Starlette instead of FastAPI (D-004), hand-written CSS design system instead of Tailwind (D-007), tiny in-house router instead of React Router (D-008), Node's built-in test runner + Playwright instead of Vitest (D-009), direct REST call to Anthropic instead of the SDK (D-010).
