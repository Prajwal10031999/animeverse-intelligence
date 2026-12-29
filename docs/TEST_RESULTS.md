# Test results

Only results that actually ran are recorded here. "Offline" = synthetic fixtures; "Live" = real services.
Newest run first.

## Run 5: v0.2.0 public release check, 2026-12-29 (offline, real packages)

Environment: Linux, Python 3.13.18, Node 22.24.0, uv, Chromium 1243 via `ANIMEVERSE_CHROMIUM_PATH`.
Package registries reachable (dependencies installed from `uv.lock` / `package-lock.json`); the anime data sources
were not reachable from this environment, so live tests were not run here.

Done on a **fresh copy** without any installed packages: `./scripts/setup.sh --yes`, then `./scripts/test.sh`.

| Check | Command | Result |
|---|---|---|
| Setup from scratch | `./scripts/setup.sh --yes` | **OK**: `uv sync --frozen`, `npm ci`, `vite build` (identical asset hashes to a separate build) |
| MCP server tests | `uv run pytest` (mcp_servers/wikipedia) | **61 passed**, 3 skipped (live) |
| Backend tests | `uv run pytest` (backend) | **114 passed**, 5 skipped (live) |
| Lint incl. bandit rules | `ruff check` | **All checks passed** |
| Type check, real `@types/react` 19.3 | `npm run typecheck` | **exit 0** (first full type check; earlier runs used a stub) |
| Frontend unit tests | `npm test` | **19 passed** |
| Production build (Vite 7.3.8) | `npm run build` | **OK**: JS 279.2 kB (85.6 kB gzip), CSS 38.0 kB |
| Browser E2E (Playwright 1.66.1) | `npm run test:e2e` | **14 passed**, 0 failed |
| Start / restart / stop | `./scripts/run.sh`, run again while running, `./scripts/stop.sh` | **OK**: second start stopped the first server and replaced it; stop left no process |
| Windows scripts (`.ps1`, `.cmd`) | — | Not run in this environment; verified on Windows in Run 4 |

## Run 4: Windows PC, v0.1.1, 2026-10-31 (live, manual)

After the 0.1.1 fixes and the stronger stop/start scripts, the user reported that the app "ran perfectly":
searches (including "naruto") returned results from the live sources. Manual check, not an automated run.

## Run 1: development workspace, 2026-10-31 (offline, v0.1.0)

Environment: Linux, Python 3.13.16, Node 22.22.0, Chromium (Playwright 1.56.0).
**No internet**: the egress policy rejects AniList, Jikan, Kitsu, MangaDex, Wikipedia, PyPI and npm (proxy 403;
see DECISION_LOG D-003). Packages came from a pre-installed offline set.

| # | Check | Command | Result |
|---|---|---|---|
| 1 | Wikipedia MCP server tests (incl. real stdio subprocess protocol test) | `cd mcp_servers/wikipedia; python -m pytest -q` | **61 passed**, 3 skipped (live) |
| 2 | Backend unit + connector + integration (incl. real MCP client ↔ real MCP server over stdio) | `cd backend; python -m pytest -q` | **110 passed**, 5 skipped (live), 1 warning (Starlette TestClient deprecation, harmless) |
| 3 | Lint incl. bandit security rules | `ruff check backend/src backend/tests mcp_servers/wikipedia/src` | **All checks passed** |
| 4 | Type check (React types stubbed, D-019) | `npm run typecheck:offline` | **exit 0** |
| 5 | Frontend unit tests | `npm test` | **19 passed**, 0 failed |
| 6 | Production build (esbuild) | `node scripts/build-offline.mjs` | **OK**: app.js 275.2 kB, app.css 35.3 kB |
| 7 | Browser E2E, real backend in sample-data mode | `npm run test:e2e` | **14 passed**, 0 failed (68 s) |
| 8 | MCP protocol smoke test | `python scripts/mcp_smoke.py` | Protocol checks **PASS** (start + initialise 0.8 s, 4 tools discoverable, input schema, prompt `encyclopedia_profile`, resource template `wikipedia://{language}/page/{pageid}`, invalid input rejected, clean shutdown). Live calls **FAIL as expected offline**: `[upstream_error] Could not reach Wikipedia (ConnectError)` |
| 9 | Live provider tests | `ANIMEVERSE_LIVE_TESTS=1 …` | **Not run: blocked** (no internet in that environment) |
| 10 | PowerShell scripts | `scripts\*.ps1` | **Not run**: no PowerShell in that environment |
| 11 | Vite build / full `tsc` with real `@types/react` | `npm run build`, `npm run typecheck` | **Not run**: packages not installable offline |

### Excerpt: E2E run

```
ok 1 - E2E-01 search for an anime title and open the correct entity
ok 2 - E2E-02 manga and its anime adaptations are related but distinct entities
ok 3 - E2E-03 ambiguous title shows a selection list instead of auto-picking
ok 4 - E2E-04 quick spoiler-free report with citations
ok 5 - E2E-05 deep full-spoiler report requires an explicit reveal and is labelled
ok 6 - E2E-06 conflicting and unavailable source data are shown honestly
ok 7 - E2E-07 source links and evidence are real, external and safe
ok 8 - E2E-08/09 save to library, restart the server, data persists
ok 9 - E2E-10 degraded mode: Wikipedia MCP down and Kitsu down, app still works
ok 10 - E2E-11 no credentials or secrets reach the browser
ok 11 - E2E-12 Wikipedia MCP tools are visible through the app's MCP client
ok 12 - E2E-13 sample mode banner, keyboard navigation and accessible tabs
ok 13 - E2E-14 responsive: no horizontal scrolling on a phone, nav reachable
ok 14 - E2E-15 not-found, invalid reference and offline server states
# tests 14  # pass 14  # fail 0
```

### Defects found and fixed during this run

| Found by | Defect | Fix |
|---|---|---|
| Screenshot review | Sample-data mode showed sources as "Connected and verified - live request succeeded" | Health detail now prefixed `SIMULATED (sample-data fixture, not a live connection)`, `simulated: true` (D-020); test added |
| Screenshot review | Demo LLM reported `connected_verified` | State `demo`, shown as "Demo mode - not AI" |
| Screenshot review | Home page overflowed by 210 px at phone width | Grid columns `minmax(0,1fr)`; E2E-14 guards all pages |
| Screenshot review | Country/date fields showed raw values ("JP", "1997-10-08") | Field-specific formatting; unit test added |
| E2E-13 | Focus jumped to the page heading on first load, skipping "Skip to content" | Focus only moves on in-app navigation |
| E2E-01 | Suggestions popped open on page load (autofocus) | Open on click/typing, not on focus |
| Review | MCP `pyproject.toml` referenced a missing README (would break `uv sync`) | README written |

## Run 2: Windows PC, first real-world use (2026-10-31, evidence from the app database)

Not an automated test run: the app was started and searched for "naruto" and "Berserk". The local database
(`data\animeverse.sqlite3`, copied for inspection) recorded:

| Source | Recorded state | Evidence |
|---|---|---|
| AniList | connected_verified ("live request succeeded", 07:31:04Z) | 6 cached 200 responses, incl. trending |
| Kitsu | connected_verified (07:31:04Z) | 6 cached 200 responses from `kitsu.io/api/edge/anime` and `/manga` |
| MangaDex | connected_verified (07:31:03Z) | 3 cached 200 responses from `api.mangadex.org/manga` |
| Jikan | temporarily_unavailable: `timeout: request timed out` (07:32:12Z) | no successful response |
| Wikipedia | no health row (search does not call it) | - |

So the setup script, server start, migrations and three live connectors **worked on Windows**. Problem found: the
"naruto" search (07:29:54Z) waited for Jikan's retries (over 2 minutes), and the page appeared stuck on "Loading".
Fixed in 0.1.1 (D-023); see Runs 3 and 4.

## Run 3: development workspace, 2026-10-31 (offline, after the 0.1.1 fix)

| Check | Result |
|---|---|
| Backend tests incl. new `test_slow_provider.py` | **114 passed**, 5 skipped (live) |
| Ruff | **All checks passed** |
| Frontend type check (offline stub) / unit tests | **exit 0** / **19 passed** |
| Production build (esbuild) | **OK**: app.js 276.6 kB, app.css 37.2 kB |
| Browser E2E (sample-data server) | **14 passed**, 0 failed |
