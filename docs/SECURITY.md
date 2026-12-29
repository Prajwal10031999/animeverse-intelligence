# Security and privacy

AnimeVerse is a **local development-grade server** for one person on one computer. It isn't hardened for
exposure to a network or the internet, and it refuses to start on a non-loopback address.

## Controls in place

| Area | Control | Where |
|---|---|---|
| Network exposure | Binds to `127.0.0.1`; refuses non-loopback `ANIMEVERSE_HOST` | `animeverse/__main__.py` |
| DNS rebinding | `Host` header must be `127.0.0.1:<port>` / `localhost:<port>` → else 421 | `api/security.py` |
| CSRF on the local library | Mutations need `X-AnimeVerse-Client: web` (a custom header forces a CORS preflight) and, if present, an allowed `Origin` | `api/security.py` |
| CORS | Only the Vite dev origins (`127.0.0.1:5173`, `localhost:5173`) plus configured origins; no credentials | `api/app.py` |
| Request size | Bodies over 256 kB → 413 | `api/security.py` |
| Input validation | Pydantic models for every query/body; reference format checked; integer ids checked | `api/app.py`, services |
| Errors | Uniform JSON errors; unexpected exceptions are logged server-side and return `internal_error` without trace | `api/errors.py` |
| Browser hardening | CSP (`script-src 'self'`, image hosts allow-listed, `frame-ancestors 'none'`), `nosniff`, `no-referrer`, `X-Frame-Options: DENY`, COOP | `api/security.py` |
| Outbound requests (SSRF) | Host allow-list per provider; `follow_redirects=False`; TLS verification always on; timeouts; bounded retries honouring `Retry-After`; per-provider rate limiter; response size cap | `animeverse/http.py` |
| Wikipedia MCP server | Read-only tools only; language allow-list fixes the host to `<lang>.wikipedia.org`; no URL-fetch or shell tools; logs on stderr | `mcp_servers/wikipedia` |
| Untrusted content | Provider and Wikipedia text is rendered as plain text by React (no `dangerouslySetInnerHTML`); only `http(s)` links are rendered (`safeHref`); evidence is wrapped and marked untrusted in LLM prompts, which tell the model to ignore embedded instructions; LLM output is schema-validated and citation-checked, never executed | `frontend/src/lib/format.ts`, `agent/` |
| Secrets | Only in `.env` (git-ignored); `.env.example` has placeholders; keys never logged, never in `/health`, never in the frontend bundle (checked by E2E-11) | `config.py` |
| Personal data | Library, notes and history stay in local SQLite; not sent to data providers; clear buttons in the UI | `services/library.py` |
| Data sources' terms | No chapter/page download, no MangaDex image hot-linking, short cache TTLs, descriptive User-Agent, polite rate limits | `docs/DATA_SOURCE_REGISTER.md` |

## What goes to third parties

- **Data providers** (AniList, Jikan, Kitsu, MangaDex, Wikipedia): the search text and the IDs of titles you open,
  plus a User-Agent naming the app and, if set, your `ANIMEVERSE_CONTACT`.
- **Anthropic** (only if `LLM_PROVIDER=anthropic`): the source evidence for the requested report. Your library
  and notes are never sent.
- **Ollama** runs locally; `OLLAMA_BASE_URL` must be a loopback address.
- Cover images load directly from provider CDNs in your browser (`no-referrer`).

## Known limitations

- No user accounts or authentication: anyone who can run programs as you on your computer can use the API.
- `style-src 'unsafe-inline'` is allowed (React inline style for title banners).
- Dependency versions are pinned by `backend/uv.lock`, `mcp_servers/wikipedia/uv.lock` and
  `frontend/package-lock.json` (D-025). Re-run `uv lock --upgrade` and `npm audit` periodically.
- To expose this on a network you'd need a production ASGI deployment, TLS, authentication, and rate limiting
  per client. That's out of scope for v1.

## Review performed (Stage 19)

Static review of the code paths above plus automated checks: ruff with the `S` (bandit) rule set on backend and MCP
code, tests for SSRF host blocking, redirects, oversized responses, CSRF/origin/host rejection, invalid input, secret
non-exposure (E2E-11), and protocol-safe MCP logging. Results: `docs/TEST_RESULTS.md`.
