# Changelog

## 0.2.0 (2026-12-29): first public release

### Added
- Runs on **macOS and Linux** as well as Windows: `scripts/setup.sh`, `run.sh`, `stop.sh`, `test.sh`.
- Exact dependency versions are committed: `backend/uv.lock`, `mcp_servers/wikipedia/uv.lock`,
  `frontend/package-lock.json`. Setup uses `uv sync --frozen` and `npm ci`.
- `LICENSE` (MIT), `CONTRIBUTING.md`, `.gitattributes`, and GitHub Actions CI (Ubuntu + Windows).
- Browser tests can reuse an installed Chromium via `ANIMEVERSE_CHROMIUM_PATH`.

### Changed
- Playwright 1.56.0 → 1.66.1. The interface is built with Vite (hashed asset names, so browsers never keep a stale copy).
- README rewritten for anyone cloning the project; docs no longer refer to a specific computer or build session.
- Windows: `Start AnimeVerse.cmd` stops any older running copy first; `Stop AnimeVerse.cmd` added; server and
  launcher write logs to `data/logs/`; the server refuses to start a second copy on the same port.

### Removed
- The offline React type stub (`tsconfig.offline.json`, `tests/offline-types`): the real type check now runs.

## 0.1.1 (2026-10-31): searches no longer hang on a slow source

### Fixed
- **Search stuck on "Loading"** (first real-world run on Windows): AniList, Kitsu and MangaDex answered in about 2 s,
  but Jikan never answered. The search waited for every source, and each Jikan request could take 15 s and was
  retried, so results took minutes. Now:
  - every source gets a time budget (search 9 s, suggestions 5 s, opening a title 10 to 20 s, Wikipedia 15 s, "Check
    connection now" 15 s); results from the sources that answered are shown without the slow one;
  - a source that times out or can't be reached is skipped for 90 s (a "cool-down"), so the next search doesn't
    wait for it again. "Check connection now" always makes a real request;
  - a timed-out request is no longer retried, and the per-request timeout is 12 s (was 15 s);
  - type-ahead suggestions ask only AniList, so they never queue behind slow sources;
  - the browser gives up after 45 s (3 min for AI reports) with a clear message instead of loading forever;
  - loading states show elapsed seconds and say what is happening.
- Trending titles on the home page are time-limited too.

### Changed (interface)
- Home hero shows a wall of real trending covers from AniList behind the search box; a plainer headline.
- Title pages get a soft colour backdrop made from the title's own cover.
- A failed or skipped source shows as one quiet line instead of a yellow warning box.
- Labels are sentence case instead of ALL CAPS; larger covers in search results.

### Tests
- New `backend/tests/integration/test_slow_provider.py` (4 tests) reproduces the hanging-source case for search,
  suggestions, title pages and connection checks.

## 0.1.0 (2026-10-31): first release, offline-verified

### Added
- Wikipedia MCP server (official MCP Python SDK, stdio): `search_wikipedia`, `get_wikipedia_article`,
  `get_related_pages`, `get_wikipedia_page_metadata`, resource `wikipedia://{language}/page/{pageid}`, prompt
  `encyclopedia_profile`.
- Python backend: AniList, Jikan, Kitsu and MangaDex adapters behind a safe HTTP client (allow-list, retries,
  `Retry-After`, rate limits, cache, size cap); source registry with evidence-based health; ID-based entity
  resolution; field-level evidence and reconciliation; SQLite with migrations and backups.
- AI layer: Anthropic, Ollama, demo and none providers; bounded agent with citation validation and spoiler screen.
- REST API v1 with OpenAPI document, CSRF / Host / Origin protection and security headers.
- React + TypeScript interface: home with search, filters, suggestions, recent and trending titles; results with
  disambiguation; title pages with 10 sections; relationship explorer; person and studio pages; library with
  favourites, lists, progress, notes and collections; sources and settings page; about and privacy page; light and
  dark themes; responsive and keyboard accessible.
- Tests: 61 MCP, 110 backend, 19 frontend unit, 14 browser end-to-end. Live test suite, ready to run.
- Windows launchers and scripts: setup, run, dev, test (`-Live`), MCP smoke test.
- Documentation set in `docs/`.

### Known limitations
- Live verification against the real services and the first Windows run are pending (see PROJECT_STATUS.md).
