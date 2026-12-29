"""The backend's McpSupervisor launches OUR real Wikipedia MCP server over stdio (scenario 12).

Offline, Wikipedia calls must fail as controlled `SourceError`s; online they must return hits.
"""

from __future__ import annotations

import asyncio
import os

import pytest

from animeverse.http import SourceError
from animeverse.sources.wikipedia_mcp import EXPECTED_TOOLS, McpSupervisor, WikipediaSource

pytestmark = pytest.mark.anyio


async def test_supervisor_starts_real_server_and_calls_tool(settings):
    os.environ["WIKIPEDIA_MCP_MAX_RETRIES"] = "0"
    sup = McpSupervisor(settings)
    sup.start()
    try:
        for _ in range(100):
            if sup.running:
                break
            await asyncio.sleep(0.1)
        assert sup.running, sup.last_error
        assert EXPECTED_TOOLS <= sup.tools
        wiki = WikipediaSource(sup)
        results = []
        wiki.on_result = lambda p, ok, d: results.append((p, ok))
        try:
            res = await wiki.search("Berserk manga", limit=3)
        except SourceError as exc:  # offline build environment
            assert exc.provider == "wikipedia" and exc.kind in ("unavailable", "timeout")
            assert results == [("wikipedia", False)]
        else:  # online
            assert res["hits"] and results == [("wikipedia", True)]
        with pytest.raises(SourceError) as bad:
            await sup.call_tool("search_wikipedia", {"query": ""})
        assert bad.value.kind in ("client_error", "unavailable")
    finally:
        await sup.stop()
    assert not sup.running


async def test_supervisor_reports_unavailable_when_command_is_broken(settings):
    settings.mcp_command = ("definitely-not-a-real-command-xyz",)
    sup = McpSupervisor(settings, restart_delay=0.1)
    sup.ready_timeout = 1.0
    sup.start()
    try:
        await asyncio.sleep(0.5)
        assert not sup.running and sup.last_error
        sup._ready.clear()
        with pytest.raises(SourceError) as err:
            await asyncio.wait_for(sup.call_tool("search_wikipedia", {"query": "x"}, timeout=1), 20)
        assert err.value.kind == "unavailable"
    finally:
        await sup.stop()
