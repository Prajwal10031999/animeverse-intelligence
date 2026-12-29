# Project status

Last updated: 2026-12-29 (v0.2.0). Vocabulary from PROJECT_GOVERNANCE.md: *Not started · In progress ·
Implemented, not tested · Tested and passed · Failed · Blocked*. **(offline)** = verified against fixtures;
**(live)** = against the real service. Evidence: [TEST_RESULTS.md](TEST_RESULTS.md).

## Components

| Component | Status | Evidence |
|---|---|---|
| Wikipedia MCP server (4 tools, resource, prompt, stdio) | Tested and passed (offline) | 61 tests incl. a real stdio protocol test; `scripts/mcp_smoke.py` protocol checks |
| Data-source adapters: AniList, Jikan, Kitsu, MangaDex | Tested and passed (offline) · used live on Windows | Connector tests; Run 2 recorded live 200 responses from AniList, Kitsu and MangaDex |
| Source registry, health states, time budgets, cool-down | Tested and passed (offline) · live on Windows | `test_slow_provider.py`; Run 4 |
| Entity resolution and field reconciliation | Tested and passed (offline) | Unit tests; E2E-02, E2E-06 |
| Evidence, caching, SQLite migrations | Tested and passed (offline) | Migration/backup tests; restart persistence (E2E-08/09) |
| AI provider layer (none, demo, Ollama, Anthropic) | Tested and passed (offline, mocked APIs) | A live AI call needs a local Ollama model or an Anthropic API key and has not been recorded |
| Report agent (bounded loop, citation check, spoiler screen) | Tested and passed (offline) | `test_agent.py`; E2E-04, E2E-05 |
| REST API + security checks | Tested and passed (offline) | API integration tests; E2E-11 |
| Web interface (all pages, light/dark, phone layout, keyboard) | Tested and passed | 19 unit + 14 browser tests; full `tsc`; Vite build |
| Windows scripts (`.ps1`, `.cmd`) | Tested and passed (manual, Windows) | Run 4 |
| macOS / Linux scripts (`.sh`) | Tested and passed (Linux) | Run 5 (fresh copy: setup, run, restart, stop, test). Not yet run on macOS |
| GitHub Actions CI | Implemented, not tested | Runs on the first push to GitHub |

## Known gaps / next steps

1. Record an automated live run: `./scripts/test.sh --live` (or `scripts\test.ps1 -Live`).
2. Run the `.sh` scripts on macOS once.
3. Kitsu adapter does not request staff or relationship includes yet (DATA_SOURCE_REGISTER).
4. Official studio/publisher sources are an extension point only (state `not_implemented`).
5. Optional: an OpenAI-compatible AI provider (OpenAI, Groq, LM Studio, …) next to Ollama and Anthropic.
