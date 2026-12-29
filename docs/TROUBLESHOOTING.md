# Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| macOS/Linux: `permission denied` running `./scripts/setup.sh` | Execute bit lost (for example after downloading a ZIP) | `chmod +x scripts/*.sh`, or run `bash scripts/setup.sh` |
| macOS: browser doesn't open by itself | No `open` access from the terminal | Open <http://127.0.0.1:8000> manually |
| Browser tests fail with "Executable doesn't exist" | Playwright's Chromium not installed | `cd frontend && npx playwright install chromium`, or set `ANIMEVERSE_CHROMIUM_PATH` to an installed Chromium |
| Double-clicking a `.cmd` flashes and closes | Script error before `pause` | Open PowerShell in the project folder and run `powershell -ExecutionPolicy Bypass -File scripts\setup.ps1` to read the message |
| "running scripts is disabled on this system" | PowerShell execution policy | Use the `.cmd` launchers or prefix with `powershell -ExecutionPolicy Bypass -File …` (affects only that run) |
| `uv` not found after installing it | PATH not refreshed | Close the window, open a new one, and run setup again. uv installs to `%USERPROFILE%\.local\bin` |
| `uv sync` fails to download | No internet, proxy, or antivirus blocking | Check the connection; behind a proxy set `HTTPS_PROXY`. Re-run setup |
| "AnimeVerse is not set up yet" | `backend\.venv` missing | Run `Setup AnimeVerse.cmd` |
| Browser shows "The web interface has not been built yet" | `frontend\dist` missing | Re-run setup (with Node.js installed), or restore `frontend\dist` from the delivered project |
| Footer shows an older version after an update, or a search hangs after updating | An older AnimeVerse is still running in the background and answering instead of the new one | Windows: double-click `Stop AnimeVerse.cmd`, then `Start AnimeVerse.cmd`. macOS/Linux: `./scripts/stop.sh`, then `./scripts/run.sh` (start also stops old copies itself). Logs: `data\logs\launcher.log`, `data\logs\server.log` |
| "Port 8000 is already in use" | App already running, or another program uses 8000 | Use the open window, or set `ANIMEVERSE_PORT=8010` in `.env` |
| Red banner "Server not reachable" | Backend window was closed | Start it again; the page reconnects by itself |
| A source shows **Temporarily unavailable** | Provider outage, rate limit (429) or no internet | The rest of the app keeps working. Press **Check connection now** later. Jikan in particular is rate-limited and sometimes slow |
| A source stays **Configured, not yet verified** | No request to it has succeeded yet | Search for something, or press **Check connection now** |
| Wikipedia is unavailable but the others work | MCP server process failed to start | Sources page → Wikipedia card shows the last MCP error. Run `backend\.venv\Scripts\python.exe -m wikipedia_mcp` to see it directly (it waits for input; press Ctrl+C) |
| Reports say "AI summaries are unavailable" | `LLM_PROVIDER=none` (default) | See README → "AI summaries" to enable Ollama (free) or Anthropic (paid) |
| Ollama: "missing credentials" / model not found | `OLLAMA_MODEL` empty or not pulled | `ollama list`, then set `OLLAMA_MODEL` to one of the names shown |
| Anthropic: 401 / "missing credentials" | Key missing or wrong | Check `ANTHROPIC_API_KEY` in `.env`, restart, then Sources → **Send a test request** |
| Anthropic: model not found | `ANTHROPIC_MODEL` not available to your account | Set `ANTHROPIC_MODEL` to a current model ID from <https://docs.claude.com/en/docs/about-claude/models> |
| Covers don't show | The provider has no image, or the image CDN is blocked | A typographic placeholder is shown instead, by design |
| Search finds nothing for a manhwa | English title differs | Try the romanised or Korean title, or the filter **All** |
| Wrong work opened | Similar titles | Results never auto-pick; use the year/type badges on the results page |
| Want to start over | | Stop the app and delete `data\animeverse.sqlite3` (your library is lost), or use Library → Your data |
| `npm run typecheck` fails after a dependency update | Type changes in `@types/react` | Report the output; `npm run build` still works |

## Logs

- The app logs to its console window (never API keys or library content).
- Test runs: `data\test-logs\<timestamp>.log`.
- Health JSON: <http://127.0.0.1:8000/api/v1/health>.

## Resuming development

Read `docs/PROJECT_STATUS.md` → `docs/DECISION_LOG.md` → `docs/TEST_RESULTS.md`, then run `scripts\test.ps1` to
confirm the last passing state before changing anything.
