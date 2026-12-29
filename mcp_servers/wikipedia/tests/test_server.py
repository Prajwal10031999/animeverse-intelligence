"""MCP-level tests using the SDK's in-process client (real MCP request handling, mocked HTTP)."""

from __future__ import annotations

import json

import httpx
import pytest
from mcp import Client

from wikipedia_mcp.server import build_server

pytestmark = pytest.mark.anyio

EXPECTED_TOOLS = {
    "search_wikipedia",
    "get_wikipedia_article",
    "get_related_pages",
    "get_wikipedia_page_metadata",
}


async def test_tools_are_discoverable_with_schemas(make_client):
    client, _ = make_client()
    async with Client(build_server(client)) as mcp:
        tools = {t.name: t for t in (await mcp.list_tools()).tools}
    assert set(tools) == EXPECTED_TOOLS
    search = tools["search_wikipedia"]
    assert search.input_schema["required"] == ["query"]
    assert search.input_schema["properties"]["limit"]["maximum"] == 20
    assert search.output_schema is not None and "hits" in search.output_schema["properties"]
    for t in tools.values():
        assert t.annotations.read_only_hint is True and t.annotations.destructive_hint is False
        assert t.description


async def test_search_tool_returns_structured_content(make_client):
    client, _ = make_client()
    async with Client(build_server(client)) as mcp:
        res = await mcp.call_tool("search_wikipedia", {"query": "Berserk", "limit": 3})
    assert res.is_error is False
    assert res.structured_content["hits"][0]["title"] == "Berserk (manga)"
    assert json.loads(res.content[0].text)["query"] == "Berserk"


async def test_article_tool(make_client):
    client, _ = make_client()
    async with Client(build_server(client)) as mcp:
        res = await mcp.call_tool("get_wikipedia_article", {"title": "Berserk (manga)", "max_chars": 5000})
    assert res.is_error is False
    sc = res.structured_content
    assert sc["pageid"] == 1188452 and sc["sections"][1]["title"] == "Plot"
    assert sc["source"]["retrieved_at"].endswith("Z")


@pytest.mark.parametrize(
    "name,args",
    [
        ("search_wikipedia", {"query": ""}),
        ("search_wikipedia", {"query": "x", "limit": 99}),
        ("search_wikipedia", {"query": "x", "language": "../../etc"}),
        ("search_wikipedia", {}),
        ("get_wikipedia_article", {}),
        ("get_wikipedia_article", {"title": "a", "pageid": 3}),
        ("get_wikipedia_article", {"pageid": -1}),
        ("get_related_pages", {"title": "x", "limit": 0}),
    ],
)
async def test_invalid_calls_return_controlled_errors(make_client, name, args):
    client, rec = make_client()
    async with Client(build_server(client)) as mcp:
        res = await mcp.call_tool(name, args)
    assert res.is_error is True
    assert rec.requests == []


async def test_missing_page_is_controlled_error(make_client):
    client, _ = make_client()
    async with Client(build_server(client)) as mcp:
        res = await mcp.call_tool("get_wikipedia_article", {"title": "Does Not Exist Page"})
    assert res.is_error is True and "[not_found]" in res.content[0].text


async def test_upstream_failure_is_controlled_error(make_client):
    client, _ = make_client(lambda r: httpx.Response(503), max_retries=0)
    async with Client(build_server(client)) as mcp:
        res = await mcp.call_tool("search_wikipedia", {"query": "Berserk"})
    assert res.is_error is True and "[upstream_error]" in res.content[0].text


async def test_resource_template_and_read(make_client):
    client, _ = make_client()
    async with Client(build_server(client)) as mcp:
        templates = (await mcp.list_resource_templates()).resource_templates
        assert templates[0].uri_template == "wikipedia://{language}/page/{pageid}"
        res = await mcp.read_resource("wikipedia://en/page/1188452")
    data = json.loads(res.contents[0].text)
    assert data["pageid"] == 1188452


async def test_prompt(make_client):
    client, _ = make_client()
    async with Client(build_server(client)) as mcp:
        prompts = (await mcp.list_prompts()).prompts
        assert prompts[0].name == "encyclopedia_profile"
        safe = await mcp.get_prompt("encyclopedia_profile", {"title": "Berserk", "spoiler_mode": "safe"})
        full = await mcp.get_prompt("encyclopedia_profile", {"title": "Berserk", "spoiler_mode": "full"})
    assert "Do NOT reveal" in safe.messages[0].content.text
    assert "Contains spoilers" in full.messages[0].content.text
