# Contributing to AnimeVerse Intelligence

Thanks for helping. Bug reports, data-source fixes, tests and documentation improvements are all welcome.

## Getting set up

1. Install [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org) 20.19+.
2. Run `./scripts/setup.sh` (macOS/Linux) or `scripts\setup.ps1` (Windows).
3. Install the browser for the end-to-end tests once: `cd frontend && npx playwright install chromium`.
4. Run everything: `./scripts/test.sh` or `scripts\test.ps1`. All checks should pass before you change anything.

For development with hot reload, start the backend (`backend/.venv/bin/python -m animeverse`) and, in another
terminal, `cd frontend && npm run dev`, then open <http://127.0.0.1:5173>.

## Ground rules

These keep the app trustworthy; pull requests that break them won't be merged.

- **Never invent data.** Unknown values stay unknown. Every displayed fact keeps its source, link and retrieval time.
- **Never merge works by name alone.** Records are joined only through IDs a source declares
  (`backend/src/animeverse/resolution/clustering.py`).
- **Respect the data sources.** Use their documented APIs and rate limits, keep the descriptive User-Agent, and
  don't add scraping, chapter/page downloads or image hot-linking a source forbids. Check
  `docs/DATA_SOURCE_REGISTER.md` before adding a source.
- **Tests run offline.** Use the fixtures in `backend/tests/fixtures/`. Anything that calls a real service is marked
  `live` and only runs with `ANIMEVERSE_LIVE_TESTS=1`. Tests must never touch `data/`.
- **No secrets in code.** Keys belong in `.env` only; `.env.example` holds placeholders.
- **Record decisions.** A change to architecture or a locked decision gets an entry in `docs/DECISION_LOG.md`.

## Pull requests

- Keep each pull request focused on one change, and add or update tests for it.
- Run `./scripts/test.sh` (or `scripts\test.ps1`) and make sure CI is green.
- Python is formatted and linted with ruff (`uv run ruff check src tests` in `backend/`); line length 120.
- Update the docs that describe what you changed (README, `docs/API_SPEC.md`, etc.) and add a line to `CHANGELOG.md`.

## Reporting bugs

Please include your OS, the app version (shown in the page footer), what you did, what you expected, and the
relevant lines from `data/logs/server.log`. Remove anything personal from logs before sharing them.

## Security issues

Please don't open a public issue for a security problem. Contact the maintainers privately (for example through
GitHub's "Report a vulnerability" button on the repository's Security tab).
