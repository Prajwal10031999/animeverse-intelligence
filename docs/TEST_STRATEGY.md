# Test strategy

Two kinds of tests, never mixed:

- **Offline (deterministic):** provider responses come from **synthetic** fixtures written to match each API's
  documented response shape (`backend/tests/fixtures/synthetic_providers.py`, labelled `[synthetic fixture]`).
  They prove our logic, not the providers' current behaviour.
- **Live** (`ANIMEVERSE_LIVE_TESTS=1`, run by `scripts\test.ps1 -Live`): real requests to AniList, Jikan, Kitsu,
  MangaDex and Wikipedia (through our MCP server over stdio). A live criterion counts as passed only when a live
  run is recorded in `TEST_RESULTS.md`.

All tests use temporary databases. Automated tests never touch `data/animeverse.sqlite3`.

## Layers

| Layer | Tool | Location | What it covers |
|---|---|---|---|
| MCP server unit + protocol | pytest | `mcp_servers/wikipedia/tests` | Input validation, empty/invalid input, missing pages, disambiguation, malformed responses, timeouts, 429 + `Retry-After`, upstream 5xx, size bounds, language allow-list; **real stdio subprocess**: initialise, list tools, call tools, stdout carries only JSON-RPC, clean shutdown |
| MCP live | pytest (`live`) + `scripts/mcp_smoke.py` | `tests/test_live.py` | Real search, article and related-pages calls; tool/prompt/resource discovery; controlled errors |
| Backend unit | pytest | `backend/tests/unit` | Title normalisation, CJK, similarity, content-type classification (manga/manhwa/manhua/webtoon/novels), status mapping, ref parsing, **no merge on title alone**, merge only on declared IDs, field-priority reconciliation, conflicts, unknown stays unknown, date precision, migrations (fresh, idempotent, backup, rollback), settings/secrets, HTML/spoiler stripping, evidence spoiler filter, prompt-injection escaping, report schema + citation checks |
| Connectors | pytest + `httpx.MockTransport` | `backend/tests/connectors` | Request construction (URL, params, GraphQL body, headers), parsing, empty results, missing optional fields, bad shapes, 404, 429, 5xx retries, client errors not retried, timeouts, connection errors, malformed JSON, size cap, SSRF host/scheme/redirect blocking, cache hit/expiry |
| Backend integration | pytest + Starlette TestClient | `backend/tests/integration` | Search across sources with **Kitsu always down** (partial outage), ambiguity, filters, entity bundle with provenance + conflicts, relations, persistence, reports (none / demo / Anthropic tool-loop / Ollama contracts), citation repair, spoiler screen, rejection, library + collections, CSRF / origin / host checks, validation errors, MCP down, source toggles, **real MCP client ↔ real MCP server over stdio** |
| Frontend unit | `node:test` + `tsx` | `frontend/tests/unit` | Formatting helpers (never invent values), router, `safeHref`, API client (CSRF header only on mutations, error mapping, network failure, encoding), server-rendered components: report labels (AI / demo / excerpts), citations → evidence anchors, unsafe URLs not linked, spoiler flag, conflicts, unknown values, outage row |
| Type check | `tsc` | `tsconfig.json` | |
| Browser E2E | Playwright + Chromium, real backend in sample-data mode | `frontend/tests/e2e/app.e2e.mjs` | The 12 required scenarios + accessibility, responsive, error states (see below) |

## Required end-to-end scenarios → tests

| # | Required scenario | Test |
|---|---|---|
| 1 | Search anime title, open correct entity | E2E-01 |
| 2 | Manga with anime adaptation: related but distinct | E2E-02 (+ backend `test_entity_bundle_manga_with_distinct_adaptations`) |
| 3 | Multiple plausible matches | E2E-03 |
| 4 | Quick spoiler-free report | E2E-04 |
| 5 | Deep full-spoiler report when an LLM is configured | E2E-05 (demo provider) + backend `test_full_spoiler_mode_allows_plot_and_labels_scope` (Anthropic contract, mocked). **Live LLM: needs your key or Ollama** |
| 6 | Unavailable or conflicting data | E2E-06, E2E-10 |
| 7 | Source links and evidence | E2E-07, E2E-04 |
| 8 | Save to library | E2E-08/09 |
| 9 | Restart, data persists | E2E-08/09 (server restarted mid-test) |
| 10 | Degraded mode, one provider down | E2E-10 (Wikipedia MCP down, Kitsu down) |
| 11 | No credentials exposed | E2E-11 (+ backend secret tests) |
| 12 | Real Wikipedia MCP server through the intended client | backend `test_supervisor_starts_real_server_and_calls_tool` (offline: real stdio protocol), `scripts/mcp_smoke.py` + live tests (**live: run with `--live` / `-Live`**) |

Extra: E2E-13 keyboard and tabs, E2E-14 phone width without horizontal scroll, E2E-15 not-found / invalid ref /
empty results / backend unreachable.

## Commands

```bash
./scripts/test.sh                 # macOS / Linux: everything offline
./scripts/test.sh --live          # + live provider and MCP checks
```

```powershell
scripts\test.ps1                  # Windows: everything offline
scripts\test.ps1 -Live            # + live provider and MCP checks
```

Individually: `uv run pytest` (in `backend/` or `mcp_servers/wikipedia/`), and in `frontend/`:
`npm test`, `npm run typecheck`, `npm run build`, `npm run test:e2e` (needs `npx playwright install chromium` once,
or `ANIMEVERSE_CHROMIUM_PATH` pointing at an installed Chromium). CI runs the same checks on every push
(`.github/workflows/ci.yml`).
