"""LLM provider abstraction: Anthropic (REST), Ollama (local), Demo (labelled, deterministic), None.

No provider is used unless the user configures it. No model id is invented: Anthropic defaults to the model
listed on platform.claude.com at build time (configurable); Ollama has no default model.
"""

from __future__ import annotations

import ipaddress
import json
import logging
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import httpx

from ..config import Settings
from ..http import SafeHttpClient, SourceError

log = logging.getLogger(__name__)
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"


class LLMError(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind, self.message = kind, message


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop_reason: str | None = None
    raw_content: list[dict[str, Any]] = field(default_factory=list)  # provider-native assistant content
    usage: dict[str, Any] = field(default_factory=dict)


class LLMProvider:
    name = "none"
    model: str | None = None
    supports_tools = False
    ai = True

    def status(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "model": self.model,
            "available": False,
            "detail": "No LLM provider configured. Reports show source excerpts only.",
        }

    async def chat(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        force_tool: str | None = None,
        max_tokens: int = 3000,
    ) -> LLMResponse:
        raise LLMError("unavailable", "No LLM provider configured")

    async def check(self) -> dict[str, Any]:
        return self.status()


class NoProvider(LLMProvider):
    ai = False


class AnthropicProvider(LLMProvider):
    name = "anthropic"
    supports_tools = True

    def __init__(self, settings: Settings, http: SafeHttpClient):
        self.settings, self.http = settings, http
        self.model = settings.anthropic_model

    def status(self) -> dict[str, Any]:
        if not self.settings.anthropic_api_key:
            return {
                "provider": "anthropic",
                "model": self.model,
                "available": False,
                "state": "missing_credentials",
                "detail": "LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is not set.",
            }
        return {
            "provider": "anthropic",
            "model": self.model,
            "available": True,
            "state": "configured_not_verified",
            "detail": "API key present (not shown). Paid usage is billed to your Anthropic account.",
        }

    async def chat(self, system, messages, tools=None, force_tool=None, max_tokens=3000) -> LLMResponse:
        if not self.settings.anthropic_api_key:
            raise LLMError("missing_credentials", "ANTHROPIC_API_KEY is not set")
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": messages,
            "temperature": 0.2,
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = {"type": "tool", "name": force_tool} if force_tool else {"type": "auto"}
        try:
            res = await self.http.request_json(
                "anthropic",
                "POST",
                ANTHROPIC_URL,
                json_body=body,
                use_cache=False,
                headers={
                    "x-api-key": self.settings.anthropic_api_key,
                    "anthropic-version": ANTHROPIC_VERSION,
                    "content-type": "application/json",
                },
            )
        except SourceError as exc:
            raise LLMError(exc.kind, f"Anthropic API: {exc.message}") from None
        data = res.data if isinstance(res.data, dict) else {}
        if data.get("type") == "error":
            raise LLMError("api_error", str((data.get("error") or {}).get("message", "error"))[:200])
        content = data.get("content") or []
        out = LLMResponse(stop_reason=data.get("stop_reason"), raw_content=content, usage=data.get("usage") or {})
        for block in content:
            if block.get("type") == "text":
                out.text += block.get("text", "")
            elif block.get("type") == "tool_use":
                out.tool_calls.append(
                    ToolCall(id=block.get("id", ""), name=block.get("name", ""), input=block.get("input") or {})
                )
        return out

    async def check(self) -> dict[str, Any]:
        st = self.status()
        if not st["available"]:
            return st
        try:
            await self.chat("Reply with OK.", [{"role": "user", "content": "ping"}], max_tokens=5)
        except LLMError as exc:
            return {**st, "available": False, "state": "temporarily_unavailable", "detail": exc.message}
        return {**st, "state": "connected_verified", "detail": "Live test call succeeded."}


def _is_loopback(url: str) -> bool:
    try:
        host = urlparse(url).hostname or ""
        if host == "localhost":
            return True
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class OllamaProvider(LLMProvider):
    name = "ollama"
    supports_tools = False

    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self.model = settings.ollama_model or None
        self.base = settings.ollama_base_url
        self._transport = transport

    def status(self) -> dict[str, Any]:
        if not _is_loopback(self.base):
            return {
                "provider": "ollama",
                "model": self.model,
                "available": False,
                "state": "configured_not_verified",
                "detail": "OLLAMA_BASE_URL must point to this computer (127.0.0.1/localhost).",
            }
        if not self.model:
            return {
                "provider": "ollama",
                "model": None,
                "available": False,
                "state": "missing_credentials",
                "detail": "Set OLLAMA_MODEL to a model you have pulled (e.g. run `ollama list`).",
            }
        return {
            "provider": "ollama",
            "model": self.model,
            "available": True,
            "state": "configured_not_verified",
            "detail": f"Local Ollama at {self.base}",
        }

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=self._transport, timeout=httpx.Timeout(300.0, connect=5.0), follow_redirects=False
        )

    async def chat(self, system, messages, tools=None, force_tool=None, max_tokens=3000) -> LLMResponse:
        st = self.status()
        if not st["available"]:
            raise LLMError("unavailable", st["detail"])
        schema = None
        if tools and force_tool:
            schema = next((t["input_schema"] for t in tools if t["name"] == force_tool), None)
        flat = [{"role": "system", "content": system}]
        for m in messages:
            content = m["content"]
            if isinstance(content, list):
                parts = []
                for b in content:
                    if not isinstance(b, dict):
                        parts.append(str(b))
                    elif b.get("type") == "tool_use":
                        parts.append(json.dumps(b.get("input"), ensure_ascii=False))
                    else:
                        parts.append(str(b.get("text") or b.get("content") or ""))
                content = "\n".join(p for p in parts if p)
            flat.append({"role": m["role"], "content": content})
        body: dict[str, Any] = {
            "model": self.model,
            "messages": flat,
            "stream": False,
            "options": {"temperature": 0.2, "num_predict": max_tokens},
        }
        if schema:
            body["format"] = schema
        try:
            async with self._client() as c:
                resp = await c.post(f"{self.base}/api/chat", json=body)
        except httpx.TimeoutException:
            raise LLMError("timeout", "Ollama did not answer in time") from None
        except httpx.TransportError:
            raise LLMError("unavailable", f"Cannot reach Ollama at {self.base}. Is it running?") from None
        if resp.status_code == 404:
            raise LLMError("unavailable", f"Ollama model '{self.model}' not found. Run: ollama pull {self.model}")
        if resp.status_code >= 400:
            raise LLMError("api_error", f"Ollama error HTTP {resp.status_code}")
        data = resp.json()
        text = ((data.get("message") or {}).get("content")) or ""
        out = LLMResponse(text=text, stop_reason=data.get("done_reason"))
        if schema:
            try:
                out.tool_calls.append(ToolCall(id="ollama-1", name=force_tool or "", input=json.loads(text)))
            except ValueError:
                raise LLMError("bad_output", "Ollama returned text that is not valid JSON") from None
        return out

    async def check(self) -> dict[str, Any]:
        st = self.status()
        if not _is_loopback(self.base):
            return st
        try:
            async with self._client() as c:
                resp = await c.get(f"{self.base}/api/tags")
            models = [m.get("name") for m in (resp.json().get("models") or [])]
        except (httpx.HTTPError, ValueError):
            return {
                **st,
                "available": False,
                "state": "temporarily_unavailable",
                "detail": f"Ollama is not reachable at {self.base}.",
            }
        if not self.model:
            return {**st, "installed_models": models}
        found = any(m == self.model or m.split(":")[0] == self.model for m in models)
        return {
            **st,
            "installed_models": models,
            "available": found,
            "state": "connected_verified" if found else "temporarily_unavailable",
            "detail": "Model installed." if found else f"Model '{self.model}' is not pulled.",
        }


class DemoProvider(LLMProvider):
    """Deterministic, offline, clearly labelled. For UI testing only — never presented as research."""

    name = "demo"
    model = "demo-deterministic"
    supports_tools = False

    def status(self) -> dict[str, Any]:
        return {
            "provider": "demo",
            "model": self.model,
            "available": True,
            "state": "demo",
            "detail": "DEMO MODE: reports are deterministic templates built from source excerpts, not AI.",
        }

    async def chat(self, system, messages, tools=None, force_tool=None, max_tokens=3000) -> LLMResponse:
        # Build a schema-valid report from the evidence ids/texts embedded in the prompt.
        prompt = messages[-1]["content"] if isinstance(messages[-1]["content"], str) else ""
        import re

        ev = re.findall(r'<evidence id="(E\d+)"[^>]*>\n(.*?)\n</evidence>', prompt, re.S)
        paragraphs = []
        for eid, text in ev[:3]:
            first = text.strip().split(". ")[0][:300].rstrip(".") + "."
            paragraphs.append({"text": f"[DEMO] {first}", "citations": [eid], "kind": "fact"})
        if not paragraphs:
            paragraphs = [{"text": "[DEMO] No evidence was available.", "citations": [], "kind": "interpretation"}]
        report = {
            "scope_statement": "[DEMO] Deterministic demo output built from source excerpts. Not AI analysis.",
            "summary": paragraphs[0]["text"],
            "sections": [{"heading": "Demo overview", "paragraphs": paragraphs}],
            "themes": [],
            "insufficient_evidence": ["Demo mode does not analyse the story."],
        }
        return LLMResponse(
            tool_calls=[ToolCall(id="demo-1", name=force_tool or "submit_report", input=report)], stop_reason="tool_use"
        )


def build_provider(settings: Settings, http: SafeHttpClient) -> LLMProvider:
    if settings.llm_provider == "anthropic":
        return AnthropicProvider(settings, http)
    if settings.llm_provider == "ollama":
        return OllamaProvider(settings)
    if settings.llm_provider == "demo":
        return DemoProvider()
    return NoProvider()
