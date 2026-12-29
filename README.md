# AnimeVerse Intelligence

A local research app for **anime, manga, manhwa, manhua, webtoons and light novels**. Search a title, creator or
studio, and AnimeVerse looks it up in five free public databases at once. It keeps the original work and each
adaptation apart, and shows exactly where every fact came from.

- **Runs on your own computer.** Windows, macOS or Linux, at `http://127.0.0.1:8000`. No account, no API keys.
- **Five sources:** AniList, MyAnimeList (through the unofficial Jikan API), Kitsu, MangaDex and Wikipedia.
- **Every value is traceable.** Each detail links to its source record; disagreements are shown, not hidden;
  unknown values say "Unknown" instead of guessing.
- **Story reports:** quick or deep, spoiler-free or full-spoiler, with numbered citations. Optional AI summaries
  through a free local model ([Ollama](https://ollama.com)) or the Anthropic API.
- **Its own MCP server:** a read-only Wikipedia server, built on the official
  [Model Context Protocol](https://modelcontextprotocol.io) SDK, which other AI tools can use too.
- **Personal library:** favourites, reading list, watchlist, progress, notes and collections, stored only on your
  computer.

> AnimeVerse is an information tool. It doesn't stream, download or host episodes, chapters or pages.

## Screenshots

![Home page: search box with a wall of trending covers](docs/screenshots/home.jpg)

| Search | Title page |
|---|---|
| ![Search results for Solo Leveling, grouped by work, with the status of each source](docs/screenshots/search.jpg) | ![Solo Leveling title page with tabs, source status and key facts](docs/screenshots/title.jpg) |
| Results from all sources at once. When a source is slow or down (here MyAnimeList), the app says so and shows the rest. | One page per work, with a source mark on every value and tabs for story, timeline, characters, creators, adaptations and more. |

| Story report | Sources & settings |
|---|---|
| ![Spoiler-free story report built from source excerpts](docs/screenshots/story-report.jpg) | ![Sources page showing each data source's connection status](docs/screenshots/sources.jpg) |
| Spoiler-free or full-spoiler reports. Without an AI provider, the app shows verbatim source excerpts. | Each source is shown as verified only after a real request to it has succeeded. |

<sub>Screenshots from v0.2.0 on Windows. Cover art and synopses belong to their respective rights holders and are fetched live from the public databases listed above.</sub>

---

## Quick start

### What you need

| | Required? | Notes |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | Yes | Python package manager. The setup script offers to install it, and it downloads a suitable Python by itself |
| [Node.js](https://nodejs.org) 20.19+ | No | Only to change the interface or run the browser tests; a ready-built interface is included |
| Internet connection | Yes | To install packages once, and to reach the data sources while you use the app |

### 1. Get the code

On GitHub, click **Code → Download ZIP** and unzip it, or clone the repository with `git clone`.

### 2. Install and start

**Windows:** in the project folder, double-click **`Setup AnimeVerse.cmd`**, then **`Start AnimeVerse.cmd`**.
Your browser opens at <http://127.0.0.1:8000>. Close the window, or double-click **`Stop AnimeVerse.cmd`**, to stop.

<details>
<summary>Windows, from PowerShell instead</summary>

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
powershell -ExecutionPolicy Bypass -File scripts\run.ps1
```
</details>

**macOS / Linux:**

```bash
./scripts/setup.sh      # once
./scripts/run.sh        # start (opens the browser); Ctrl+C to stop
```

Starting again while AnimeVerse is already running stops the old copy first, so you always get the current version.

---

## AI summaries (optional)

Without an AI provider, everything still works. Story reports then show **verbatim source excerpts** with
citations instead of AI-written text. To turn on AI summaries, edit `.env` (setup creates it from `.env.example`)
and restart:

| Option | Cost | Settings in `.env` |
|---|---|---|
| **Ollama**, runs on your computer | Free | Install [Ollama](https://ollama.com), run `ollama pull llama3.2:3b`, then set `LLM_PROVIDER=ollama` and `OLLAMA_MODEL=llama3.2:3b` |
| **Anthropic API** | Paid per use, billed to your own Anthropic account | `LLM_PROVIDER=anthropic`, `ANTHROPIC_API_KEY=<your key>`; optional `ANTHROPIC_MODEL` |
| Demo | Free, not AI | `LLM_PROVIDER=demo`: fixed templates for testing the interface, labelled "Demo output" |

**Sources → AI summaries → Send a test request** checks that it works. Every AI paragraph must cite the evidence
it uses; reports with invented citations are repaired once or rejected.

---

## What's in the app

| Page | What it does |
|---|---|
| **Search** | One box for titles, characters, people and studios, with type filters (anime, manga, manhwa, manhua, webtoon, light/web novel, character, person, studio). When several works share a name, you choose; it never picks for you |
| **Title** | Overview, story report, timeline, characters, creators, adaptations, related works, episodes or chapters, ratings and sources. Every value carries a source mark |
| **Relationship explorer** | Original works and anime adaptations in separate lanes by year, linked only by relationships the databases declare |
| **Person / studio** | Biography, credits, voice roles and the matching Wikipedia article |
| **Library** | Favourites, lists, progress, notes and collections, with buttons to clear your data |
| **Sources** | Live status of each source and the AI provider, on/off switches and connection checks |

A slow or unreachable source never blocks the app. Each source gets about 10 seconds, results from the others
are shown, and a source that timed out is skipped for 90 seconds.

---

## How it works

```
Browser ── React + TypeScript (frontend/) ── HTTP/JSON ──▶ Python backend (backend/), 127.0.0.1:8000
                                                            ├─ connectors: AniList (GraphQL), Jikan, Kitsu, MangaDex (REST)
                                                            ├─ entity resolution + field-level reconciliation
                                                            ├─ report agent: evidence → LLM → citation/spoiler checks
                                                            ├─ SQLite: library, cache, evidence (data/)
                                                            └─ MCP client ──stdio──▶ Wikipedia MCP server (mcp_servers/wikipedia/)
```

- Records from different databases are joined **only** when a database declares the other's ID, never because
  titles match. The 1997 *Berserk* anime and the 1989 manga stay separate works.
- Every field keeps all sources' values, with links and timestamps; a priority table per field decides which is
  shown, and disagreements are flagged.
- The Wikipedia MCP server is a separate process. Any MCP client can use it; see
  [`mcp_servers/wikipedia/README.md`](mcp_servers/wikipedia/README.md).

More detail: [architecture](docs/ARCHITECTURE.md) · [API](docs/API_SPEC.md) · [database](docs/DATABASE_DESIGN.md) ·
[data sources](docs/DATA_SOURCE_REGISTER.md) · [design decisions](docs/DECISION_LOG.md).

---

## Development

```
animeverse/
├─ backend/               Python API, connectors, agent, SQLite (tests in backend/tests)
├─ mcp_servers/wikipedia/ the read-only Wikipedia MCP server (own README and tests)
├─ frontend/              React + TypeScript app; dist/ = built interface
├─ scripts/               setup / run / stop / test for Windows (.ps1) and macOS/Linux (.sh), mcp_smoke.py
├─ docs/                  spec, architecture, API, database, security, tests, decisions, status
└─ data/                  created at runtime: your database and logs (git-ignored)
```

| Task | macOS / Linux | Windows |
|---|---|---|
| Setup | `./scripts/setup.sh` | `scripts\setup.ps1` |
| Run | `./scripts/run.sh` | `scripts\run.ps1` |
| Stop | `./scripts/stop.sh` | `scripts\stop.ps1` |
| Dev mode (hot reload, port 5173) | `backend/.venv/bin/python -m animeverse` + `cd frontend && npm run dev` | `scripts\dev.ps1` |
| All offline tests | `./scripts/test.sh` | `scripts\test.ps1` |
| + live tests against the real sources | `./scripts/test.sh --live` | `scripts\test.ps1 -Live` |

Tests: about 210 in total (MCP server, backend, frontend unit, and Playwright browser tests against the real
backend with fixture data). The browser tests need Chromium once: `cd frontend && npx playwright install chromium`.
GitHub Actions runs the same checks on every push ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)).
Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

Configuration lives in `.env`; every setting is explained in [`.env.example`](.env.example).
Problems: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

---

## Privacy and security

- The server only listens on `127.0.0.1`, so other devices can't reach it, and it refuses to start on a network
  address.
- Your library, notes and history stay in `data/animeverse.sqlite3` and are never sent to a data source.
- Data sources receive only what you search for. If you enable the Anthropic provider, the evidence for a report
  (source excerpts, never your library) is sent to Anthropic.
- API keys stay in `.env`, which is git-ignored and never sent to the browser.

This is a local single-user app, not a hardened internet service. See [docs/SECURITY.md](docs/SECURITY.md).

## Data sources and attribution

AnimeVerse is not affiliated with, or endorsed by, AniList, MyAnimeList, Jikan, Kitsu, MangaDex or the Wikimedia
Foundation. Each source's data stays under its own terms ([details](docs/DATA_SOURCE_REGISTER.md)). Wikipedia text
is available under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) and is always linked to its
article. Please keep request rates polite, and set `ANIMEVERSE_CONTACT` in `.env` so the services can reach you.

## License

[MIT](LICENSE) for the AnimeVerse code. Data shown by the app belongs to its respective sources.
