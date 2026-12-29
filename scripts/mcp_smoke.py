"""Protocol-level smoke test of the AnimeVerse Wikipedia MCP server using the official MCP Python client.

Starts `python -m wikipedia_mcp` over stdio (exactly as the backend and other MCP clients do), then:
initialize -> list tools / resources / prompts -> valid search -> article -> related pages -> metadata ->
invalid input -> missing page -> clean shutdown. Prints each step and exits non-zero on any failure.

Needs internet for the real Wikipedia calls:   backend\\.venv\\Scripts\\python.exe scripts\\mcp_smoke.py
"""

from __future__ import annotations

import asyncio
import json
import sys
import time

from mcp import Client, StdioServerParameters

EXPECTED = {"search_wikipedia", "get_wikipedia_article", "get_related_pages", "get_wikipedia_page_metadata"}
failures: list[str] = []


def check(ok: bool, label: str, detail: str = "") -> None:
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}{(' - ' + detail) if detail else ''}", flush=True)
    if not ok:
        failures.append(label)


async def main() -> int:
    params = StdioServerParameters(command=sys.executable, args=["-m", "wikipedia_mcp"])
    t0 = time.monotonic()
    async with Client(params, read_timeout_seconds=60) as mcp:
        check(True, "server started and session initialised", f"{time.monotonic() - t0:.1f}s")
        tools = {t.name: t for t in (await mcp.list_tools()).tools}
        check(EXPECTED <= set(tools), "tools discoverable", ", ".join(sorted(tools)))
        schema = tools["search_wikipedia"].input_schema if "search_wikipedia" in tools else {}
        check("query" in schema.get("properties", {}) and "query" in schema.get("required", []),
              "search_wikipedia input schema requires 'query'")
        try:
            prompts = [p.name for p in (await mcp.list_prompts()).prompts]
            templates = [r.uri_template for r in (await mcp.list_resource_templates()).resource_templates]
            check("encyclopedia_profile" in prompts, "prompt discoverable", ", ".join(prompts))
            check(any("wikipedia://" in t for t in templates), "resource template discoverable", ", ".join(templates))
        except Exception as exc:  # noqa: BLE001
            check(False, "prompts/resources listing", repr(exc))

        res = await mcp.call_tool("search_wikipedia", {"query": "Berserk manga Kentaro Miura", "limit": 3})
        hits = (res.structured_content or {}).get("hits", []) if not res.is_error else []
        check(not res.is_error and len(hits) > 0, "LIVE search_wikipedia returns real results",
              "; ".join(f"{h['title']} ({h['url']})" for h in hits[:3]) or (res.content[0].text if res.content else ""))

        if hits:
            first = hits[0]
            art = await mcp.call_tool("get_wikipedia_article",
                                      {"pageid": first["pageid"], "max_chars": 1500, "intro_only": True})
            data = art.structured_content or {}
            check(not art.is_error and bool(data.get("extract")), "LIVE get_wikipedia_article returns text",
                  f"{data.get('title')} rev {data.get('revision', {}).get('revid')} - {str(data.get('extract'))[:90]}...")
            rel = await mcp.call_tool("get_related_pages", {"pageid": first["pageid"], "limit": 5})
            pages = (rel.structured_content or {}).get("pages", [])
            check(not rel.is_error, "LIVE get_related_pages", f"{len(pages)} linked pages")
            meta = await mcp.call_tool("get_wikipedia_page_metadata", {"pageid": first["pageid"]})
            check(not meta.is_error, "LIVE get_wikipedia_page_metadata",
                  json.dumps(meta.structured_content, ensure_ascii=False)[:120] if meta.structured_content else "")

        bad = await mcp.call_tool("search_wikipedia", {"query": ""})
        check(bad.is_error, "invalid input is rejected with a controlled error",
              bad.content[0].text[:100] if bad.content else "")
        missing = await mcp.call_tool("get_wikipedia_article", {"title": "Zzqx Nonexistent Page 4815162342 AnimeVerse"})
        check(missing.is_error and "not_found" in (missing.content[0].text if missing.content else ""),
              "missing page is reported as not_found", missing.content[0].text[:100] if missing.content else "")
    check(True, "session closed and server shut down cleanly")
    print(f"\n{len(failures)} failure(s)" if failures else "\nAll MCP smoke checks passed.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
