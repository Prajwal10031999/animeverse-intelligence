"""Protocol-level tests: launch the real server as a subprocess over stdio, exactly as an MCP client would.

Upstream calls go to the real Wikipedia. Without internet they must fail *gracefully* (controlled tool error);
with internet they must succeed. Either way the protocol must stay healthy.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from mcp import Client, StdioServerParameters

pytestmark = pytest.mark.anyio

ROOT = Path(__file__).resolve().parents[1]


def server_params() -> StdioServerParameters:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["WIKIPEDIA_MCP_MAX_RETRIES"] = "0"
    env["WIKIPEDIA_MCP_TIMEOUT"] = "8"
    return StdioServerParameters(command=sys.executable, args=["-m", "wikipedia_mcp"], env=env)


async def test_stdio_initialize_discover_and_call():
    async with Client(server_params(), read_timeout_seconds=30) as mcp:
        tools = {t.name for t in (await mcp.list_tools()).tools}
        assert tools == {
            "search_wikipedia",
            "get_wikipedia_article",
            "get_related_pages",
            "get_wikipedia_page_metadata",
        }
        bad = await mcp.call_tool("search_wikipedia", {"query": ""})
        assert bad.is_error is True
        res = await mcp.call_tool("search_wikipedia", {"query": "Berserk manga", "limit": 2})
        if res.is_error:
            # Offline environment: must be a controlled upstream error, not a crash.
            assert "[upstream_error]" in res.content[0].text or "[timeout]" in res.content[0].text
        else:
            assert res.structured_content["hits"], "online: expected at least one hit"


def test_stdout_carries_only_jsonrpc_and_shutdown_is_clean():
    env = server_params().env
    proc = subprocess.Popen(
        [sys.executable, "-m", "wikipedia_mcp"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    msgs = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "raw-test", "version": "0"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "search_wikipedia", "arguments": {"query": ""}},
        },
    ]
    parsed = []
    try:
        for m in msgs:
            proc.stdin.write((json.dumps(m) + "\n").encode())
            proc.stdin.flush()
            if "id" in m:  # wait for the matching response line before sending the next message
                while True:
                    line = proc.stdout.readline()
                    assert line, "server closed stdout unexpectedly"
                    msg = json.loads(line)  # every stdout line must be a JSON-RPC message
                    parsed.append(msg)
                    if msg.get("id") == m["id"]:
                        break
        proc.stdin.close()  # client disconnect -> server must exit cleanly
        rest = proc.stdout.read().decode()
        proc.wait(timeout=20)
        err = proc.stderr.read()
    finally:
        if proc.poll() is None:
            proc.kill()
    for ln in rest.splitlines():
        if ln.strip():
            parsed.append(json.loads(ln))
    by_id = {m.get("id"): m for m in parsed}
    assert by_id[1]["result"]["serverInfo"]["name"] == "animeverse-wikipedia"
    assert len(by_id[2]["result"]["tools"]) == 4
    assert by_id[3]["result"]["isError"] is True
    assert proc.returncode == 0, err.decode()[-2000:]
    assert b"Traceback" not in err
