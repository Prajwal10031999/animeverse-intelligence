# AnimeVerse Wikipedia MCP server

A small, **read-only** [Model Context Protocol](https://modelcontextprotocol.io) server that lets an MCP client
search and read Wikipedia through the public MediaWiki Action API. AnimeVerse's backend uses it for encyclopaedic
evidence, and any other MCP client (Claude Desktop, MCP Inspector, …) can use it too.

- Language: Python ≥ 3.11, official MCP Python SDK `mcp>=2.2,<3` (`MCPServer`, stdio transport)
- Network: only `https://<lang>.wikipedia.org/w/api.php` for an allow-listed language code
- No API key needed. Sends a descriptive User-Agent as Wikimedia's API etiquette requires.

## Tools

| Tool | Input | Output |
|---|---|---|
| `search_wikipedia` | `query` (1–300 chars), `limit` (1–20, default 5), `language` (optional) | candidates: title, pageid, extract, canonical URL, `is_disambiguation`, source metadata |
| `get_wikipedia_article` | `title` **or** `pageid`, `language`, `max_chars` (200–100 000), `intro_only` | canonical title, pageid, plain-text extract, sections, URL, revision id + timestamp, retrieval timestamp, licence |
| `get_related_pages` | `title` or `pageid`, `limit` (1–50) | linked articles (title, pageid, extract, URL). The relationship is "linked from the article" — nothing more is claimed |
| `get_wikipedia_page_metadata` | `title` or `pageid`, `language` | last revision, length, categories, language links, disambiguation flag |

All tools are annotated `readOnlyHint=true`, validate input, bound result sizes, and return structured output.
Errors come back as MCP tool errors with a clear message and code (`invalid_input`, `not_found`, `upstream_error`,
`rate_limited`, `timeout`, `malformed_response`).

## Resource and prompt

- **Resource** `wikipedia://{language}/page/{pageid}` — lead section + metadata of one article as JSON.
- **Prompt** `encyclopedia_profile(title, spoiler_mode)` — instructions for writing a cited, spoiler-aware profile using
  only the tools above.

## Engineering safeguards

Input validation (Pydantic), language allow-list (also restricts the outbound host), no redirects followed to other
hosts, timeouts, bounded retries with exponential back-off that honour `Retry-After`, serial requests with a minimum
interval, small in-memory cache, response-size cap, logs on **stderr only** (stdout carries JSON-RPC), no shell or
arbitrary-URL tools.

## Run it

Inside AnimeVerse (after `scripts/setup.sh` or `scripts\setup.ps1`), from the project root:

```bash
backend/.venv/bin/python -m wikipedia_mcp            # macOS / Linux: speaks MCP on stdin/stdout
backend\.venv\Scripts\python.exe -m wikipedia_mcp    # Windows
```

Standalone, without the rest of AnimeVerse (needs only [uv](https://docs.astral.sh/uv/)):

```bash
cd mcp_servers/wikipedia
uv sync --frozen
uv run wikipedia-mcp
```

### Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `WIKIPEDIA_MCP_LANGUAGE` | `en` | Default language (must be in the allow-list) |
| `WIKIPEDIA_MCP_CONTACT` | — | Contact (email/URL) added to the User-Agent |
| `WIKIPEDIA_MCP_TIMEOUT` | `10` | Request timeout in seconds (1–60) |
| `WIKIPEDIA_MCP_MAX_RETRIES` | `3` | Retries for transient failures (0–5) |

### Use it from any MCP client

Most desktop MCP clients (for example Claude Desktop, Cursor or VS Code) accept a server entry like this. Replace
`/path/to/animeverse` with where you cloned the project:

```json
{
  "mcpServers": {
    "animeverse-wikipedia": {
      "command": "/path/to/animeverse/backend/.venv/bin/python",
      "args": ["-m", "wikipedia_mcp"]
    }
  }
}
```

On Windows use `C:\\path\\to\\animeverse\\backend\\.venv\\Scripts\\python.exe` as the command.

### Check it with the MCP Inspector (needs Node.js)

```bash
npx @modelcontextprotocol/inspector backend/.venv/bin/python -m wikipedia_mcp
```

This opens the Inspector UI in the browser: **Connect → Tools → List tools**, then call `search_wikipedia` with
`{"query": "Berserk manga"}`. `scripts/test.sh --live` (or `scripts\test.ps1 -Live`) runs the same checks
automatically through the Python MCP client (`scripts/mcp_smoke.py`).

## Tests

```bash
cd mcp_servers/wikipedia
uv run pytest                                   # offline: client, server, real stdio protocol test
ANIMEVERSE_LIVE_TESTS=1 uv run pytest tests/test_live.py   # live: real Wikipedia
```

`tests/test_stdio_protocol.py` starts the real server as a subprocess, performs the MCP handshake, lists tools,
calls them (against a local fake MediaWiki), checks that stdout contains only JSON-RPC and that shutdown is clean.
