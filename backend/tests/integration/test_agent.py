"""Agent orchestration tests with a SCRIPTED fake Anthropic Messages API (no real model is called)."""

from __future__ import annotations

import json
import re

import httpx
import pytest
from fixtures.synthetic_providers import handler as provider_handler

from animeverse.llm.providers import AnthropicProvider, OllamaProvider


class ScriptedAnthropic:
    """Each script step is a function(request_json) -> list of content blocks."""

    def __init__(self, steps):
        self.steps = list(steps)
        self.requests: list[dict] = []
        self.headers: list[httpx.Headers] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        if request.url.host != "api.anthropic.com":
            return provider_handler(request)
        body = json.loads(request.content)
        self.requests.append(body)
        self.headers.append(request.headers)
        step = self.steps.pop(0)
        content = step(body)
        stop = "tool_use" if any(b["type"] == "tool_use" for b in content) else "end_turn"
        return httpx.Response(200, json={"id": "msg_test", "type": "message", "role": "assistant",
                                         "model": body["model"], "content": content, "stop_reason": stop,
                                         "usage": {"input_tokens": 10, "output_tokens": 10}})


def all_text(body) -> str:
    out = []
    for m in body["messages"]:
        if isinstance(m["content"], str):
            out.append(m["content"])
        else:
            for b in m["content"]:
                out.append(str(b.get("content") or b.get("text") or ""))
    return "\n".join(out)


def evidence_ids(body) -> list[str]:
    return re.findall(r'<evidence id="(E\d+)"', all_text(body))


def submit(paragraphs, summary="A dark fantasy story about a lone mercenary.", scope=None, call_id="tu_1"):
    def step(body):
        ids = evidence_ids(body)
        paras = [{"text": t, "citations": [ids[0]] if cite == "first" else cite, "kind": k}
                 for t, cite, k in paragraphs]
        return [{"type": "tool_use", "id": call_id, "name": "submit_report", "input": {
            "scope_statement": scope or "Spoiler-free overview of the Berserk manga premise.", "summary": summary,
            "sections": [{"heading": "Premise", "paragraphs": paras}], "themes": ["struggle"]}}]
    return step


def research(title):
    def step(body):
        return [{"type": "text", "text": "Let me read more."},
                {"type": "tool_use", "id": "tu_r", "name": "read_wikipedia_article", "input": {"title": title}}]
    return step


@pytest.fixture
def anthropic_client(make_client, settings):
    def _make(steps, key="sk-ant-test-SECRET-123"):
        fake = ScriptedAnthropic(steps)
        settings.llm_provider = "anthropic"
        settings.anthropic_api_key = key
        settings.anthropic_model = "claude-haiku-5-5"
        transport = httpx.MockTransport(fake.handler)
        c = make_client(transport_=transport, llm=None)
        return c, fake
    return _make


def test_anthropic_tool_loop_produces_validated_cited_report(anthropic_client):
    c, fake = anthropic_client([
        research("Berserk (manga)"),
        submit([("Guts is a lone mercenary in a dark medieval world.", "first", "fact"),
                ("The tone suggests a meditation on struggle.", [], "interpretation")]),
    ])
    r = c.post("/api/v1/reports", json={"entity_ref": "anilist:manga:30002", "depth": "deep", "spoiler_mode": "safe"})
    rep = r.json()
    assert r.status_code == 201 and rep["status"] == "complete" and rep["ai_generated"] is True
    assert rep["provider"] == "anthropic" and rep["model"] == "claude-haiku-5-5"
    # the research tool ran through the MCP-backed Wikipedia source, and spoiler sections were withheld
    assert any(t.get("tool") == "mcp:get_wikipedia_article" and t["ok"] for t in rep["tool_trace"])
    assert "Eclipse" not in json.dumps(fake.requests)  # Plot section never sent to the model in safe mode
    # request shape matches the Messages API contract
    first = fake.requests[0]
    assert first["model"] == "claude-haiku-5-5" and first["tools"][0]["name"] == "submit_report"
    assert fake.headers[0]["anthropic-version"] == "2023-06-01"
    assert fake.headers[0]["x-api-key"] == "sk-ant-test-SECRET-123"
    # the key never leaks into API responses
    assert "SECRET" not in r.text and "SECRET" not in c.get("/api/v1/health").text
    assert "SECRET" not in c.get("/api/v1/sources").text


def test_invalid_citation_is_repaired(anthropic_client):
    c, fake = anthropic_client([
        submit([("Guts is a mercenary.", ["E99"], "fact")]),
        submit([("Guts is a mercenary.", "first", "fact")], call_id="tu_2"),
    ])
    rep = c.post("/api/v1/reports", json={"entity_ref": "anilist:manga:30002"}).json()
    assert rep["status"] == "complete"
    assert any(t["step"] == "validate" and not t["ok"] and "E99" in t["detail"] for t in rep["tool_trace"])
    # the repair request told the model what was wrong
    assert "unknown evidence ids" in all_text(fake.requests[1])


def test_uncited_fact_is_relabelled_as_interpretation(anthropic_client):
    c, _ = anthropic_client([submit([("Guts is a mercenary.", "first", "fact"),
                                     ("It is widely considered influential.", [], "fact")])])
    rep = c.post("/api/v1/reports", json={"entity_ref": "anilist:manga:30002"}).json()
    kinds = [p["kind"] for p in rep["sections"][0]["paragraphs"]]
    assert kinds == ["fact", "interpretation"]
    assert any("relabelled" in w for w in rep["warnings"])


def test_spoiler_screen_repairs_then_removes(anthropic_client):
    spoiler = "In the end, Guts is betrayed by his closest ally."
    c, _ = anthropic_client([
        submit([("Guts is a mercenary.", "first", "fact"), (spoiler, "first", "fact")]),
        submit([("Guts is a mercenary.", "first", "fact"), (spoiler, "first", "fact")], call_id="tu_2"),
    ])
    rep = c.post("/api/v1/reports", json={"entity_ref": "anilist:manga:30002", "spoiler_mode": "safe"}).json()
    texts = [p["text"] for s in rep["sections"] for p in s["paragraphs"]]
    assert spoiler not in texts and "Guts is a mercenary." in texts
    assert any("spoiler screen removed" in w for w in rep["warnings"])


def test_full_spoiler_mode_allows_plot_and_labels_scope(anthropic_client):
    c, fake = anthropic_client([submit([("Guts is betrayed during the Eclipse.", "first", "fact")],
                                       scope="Covers the manga through the Golden Age arc.")])
    rep = c.post("/api/v1/reports", json={"entity_ref": "anilist:manga:30002", "spoiler_mode": "full"}).json()
    assert rep["status"] == "complete" and rep["scope_statement"].startswith("Contains spoilers:")
    assert "Eclipse" in all_text(fake.requests[0])  # plot evidence is provided in full mode
    assert "FULL-SPOILER MODE" in fake.requests[0]["system"]


def test_model_that_never_submits_is_rejected(anthropic_client):
    steps = [lambda b: [{"type": "text", "text": "I would rather chat."}]] * 12
    c, _ = anthropic_client(steps)
    rep = c.post("/api/v1/reports", json={"entity_ref": "anilist:manga:30002"}).json()
    assert rep["status"] == "rejected" and rep["ai_generated"] is False
    assert rep["sections"]  # falls back to cited source excerpts


def test_missing_key_reports_missing_credentials(anthropic_client):
    c, fake = anthropic_client([], key="")
    st = c.get("/api/v1/llm/status").json()
    assert st["state"] == "missing_credentials" and st["available"] is False
    rep = c.post("/api/v1/reports", json={"entity_ref": "anilist:manga:30002"}).json()
    assert rep["status"] == "excerpts_only" and fake.requests == []


def test_api_error_from_anthropic_falls_back(make_client, settings):
    def handler(request):
        if request.url.host == "api.anthropic.com":
            return httpx.Response(400, json={"type": "error", "error": {"type": "invalid_request_error",
                                                                        "message": "model not found"}})
        return provider_handler(request)
    settings.llm_provider, settings.anthropic_api_key = "anthropic", "k"
    c = make_client(transport_=httpx.MockTransport(handler))
    rep = c.post("/api/v1/reports", json={"entity_ref": "anilist:manga:30002"}).json()
    assert rep["status"] == "excerpts_only" and any("model not found" in w for w in rep["warnings"])


@pytest.mark.anyio
async def test_ollama_provider_contract(settings):
    seen = {}

    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llama3.2:latest"}]})
        body = json.loads(request.content)
        seen.update(body)
        return httpx.Response(200, json={"message": {"role": "assistant", "content": json.dumps({
            "scope_statement": "x", "summary": "y", "sections": [{"heading": "h", "paragraphs": [
                {"text": "t", "citations": ["E1"], "kind": "fact"}]}]})}, "done": True, "done_reason": "stop"})

    settings.ollama_model = "llama3.2"
    p = OllamaProvider(settings, transport=httpx.MockTransport(handler))
    st = await p.check()
    assert st["state"] == "connected_verified"
    resp = await p.chat("sys", [{"role": "user", "content": "hi"}],
                        tools=[{"name": "submit_report", "input_schema": {"type": "object"}}],
                        force_tool="submit_report")
    assert resp.tool_calls[0].input["summary"] == "y"
    assert seen["stream"] is False and seen["format"] == {"type": "object"}
    assert seen["messages"][0] == {"role": "system", "content": "sys"}


@pytest.mark.anyio
async def test_ollama_must_be_loopback(settings):
    settings.ollama_model, settings.ollama_base_url = "x", "http://192.168.1.20:11434"
    st = OllamaProvider(settings).status()
    assert st["available"] is False and "127.0.0.1" in st["detail"]


def test_anthropic_status_never_contains_key(settings):
    settings.anthropic_api_key = "sk-ant-SECRET"
    st = AnthropicProvider(settings, http=None).status()  # type: ignore[arg-type]
    assert "SECRET" not in json.dumps(st)
