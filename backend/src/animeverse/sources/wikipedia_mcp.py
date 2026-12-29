"""Wikipedia source, reached through OUR Wikipedia MCP server over stdio (mcp_servers/wikipedia).

`McpSupervisor` owns the MCP client session in one long-lived task, restarts the server process if it dies,
and exposes a simple `call_tool`. The backend never talks to Wikipedia directly.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import sys
from dataclasses import dataclass
from typing import Any

from mcp import Client, StdioServerParameters

from ..config import PROJECT_ROOT, Settings
from ..http import SourceError
from ..resolution.normalize import best_similarity, normalize_title
from .base import Capabilities, SourceInfo

log = logging.getLogger(__name__)
_CODE_RE = re.compile(r"\[(\w+)\]")
_MEDIUM_WORDS = (
    "manga",
    "anime",
    "manhwa",
    "manhua",
    "webtoon",
    "light novel",
    "web novel",
    "novel series",
    "television series",
    "animated",
    "film",
    "comic",
)
EXPECTED_TOOLS = {"search_wikipedia", "get_wikipedia_article", "get_related_pages", "get_wikipedia_page_metadata"}


class McpSupervisor:
    def __init__(self, settings: Settings, restart_delay: float = 2.0):
        self.settings = settings
        self.restart_delay = restart_delay
        self._client: Client | None = None
        self._ready = asyncio.Event()
        self._stop = asyncio.Event()
        self._restart = asyncio.Event()
        self._task: asyncio.Task | None = None
        self._sem = asyncio.Semaphore(1)
        self.last_error: str | None = None
        self.tools: set[str] = set()
        self.starts = 0
        self.ready_timeout = 15.0

    def server_params(self) -> StdioServerParameters:
        if self.settings.mcp_command:
            command, args = self.settings.mcp_command[0], list(self.settings.mcp_command[1:])
        else:
            command, args = sys.executable, ["-m", "wikipedia_mcp"]
        src = str(PROJECT_ROOT / "mcp_servers" / "wikipedia" / "src")
        env = {
            k: v
            for k, v in os.environ.items()
            if k.upper()
            in {
                "PATH",
                "SYSTEMROOT",
                "TEMP",
                "TMP",
                "HOME",
                "USERPROFILE",
                "APPDATA",
                "LOCALAPPDATA",
                "LANG",
                "HTTPS_PROXY",
                "HTTP_PROXY",
                "NO_PROXY",
                "SSL_CERT_FILE",
                "REQUESTS_CA_BUNDLE",
                "PYTHONIOENCODING",
                "VIRTUAL_ENV",
                "COMSPEC",
                "PATHEXT",
                "SYSTEMDRIVE",
                "WINDIR",
                "PROGRAMDATA",
            }
        }  # minimal environment: never pass API keys to the MCP server
        env["PYTHONPATH"] = src + os.pathsep + os.environ.get("PYTHONPATH", "")
        env["PYTHONIOENCODING"] = "utf-8"
        env["WIKIPEDIA_MCP_LANGUAGE"] = self.settings.wikipedia_language
        env["WIKIPEDIA_MCP_CONTACT"] = self.settings.contact
        return StdioServerParameters(command=command, args=args, env=env)

    @property
    def running(self) -> bool:
        return self._ready.is_set() and self._client is not None

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name="wikipedia-mcp-supervisor")

    async def stop(self) -> None:
        self._stop.set()
        self._restart.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=10)
            except (TimeoutError, asyncio.CancelledError, Exception):  # noqa: BLE001
                self._task.cancel()
            self._task = None

    async def _run(self) -> None:
        delay = self.restart_delay
        while not self._stop.is_set():
            try:
                async with Client(self.server_params(), read_timeout_seconds=60) as client:
                    tools = await client.list_tools()
                    self.tools = {t.name for t in tools.tools}
                    if not EXPECTED_TOOLS <= self.tools:
                        raise RuntimeError(f"MCP server is missing tools: {EXPECTED_TOOLS - self.tools}")
                    self._client = client
                    self.starts += 1
                    self.last_error = None
                    self._ready.set()
                    log.info("wikipedia MCP server ready (%d tools)", len(self.tools))
                    delay = self.restart_delay
                    self._restart.clear()
                    await self._restart.wait()
            except Exception as exc:  # noqa: BLE001 - supervisor must survive anything
                self.last_error = f"{type(exc).__name__}: {str(exc)[:200]}"
                log.warning("wikipedia MCP server unavailable: %s", self.last_error)
            finally:
                self._client = None
                self._ready.clear()
            if not self._stop.is_set():
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=delay)
                except TimeoutError:
                    pass
                delay = min(delay * 2, 60.0)

    async def call_tool(self, name: str, args: dict[str, Any], timeout: float = 45.0) -> dict[str, Any]:
        try:
            await asyncio.wait_for(self._ready.wait(), timeout=self.ready_timeout)
        except TimeoutError:
            raise SourceError(
                "wikipedia", "unavailable", f"Wikipedia MCP server is not running ({self.last_error or 'starting'})"
            ) from None
        client = self._client
        if client is None:
            raise SourceError("wikipedia", "unavailable", "Wikipedia MCP server is restarting")
        async with self._sem:
            try:
                res = await asyncio.wait_for(client.call_tool(name, args), timeout=timeout)
            except TimeoutError:
                raise SourceError("wikipedia", "timeout", "Wikipedia MCP call timed out") from None
            except Exception as exc:  # noqa: BLE001 - transport died: schedule restart
                self.last_error = f"{type(exc).__name__}"
                self._restart.set()
                raise SourceError("wikipedia", "unavailable", "lost connection to Wikipedia MCP server") from None
        if res.is_error:
            text = " ".join(getattr(c, "text", "") for c in res.content)[:300]
            m = _CODE_RE.search(text)
            code = m.group(1) if m else "upstream_error"
            kind = {
                "not_found": "not_found",
                "invalid_input": "client_error",
                "rate_limited": "rate_limited",
                "timeout": "timeout",
            }.get(code, "unavailable")
            raise SourceError("wikipedia", kind, text.replace("Error executing tool ", "").strip() or "tool error")
        if not isinstance(res.structured_content, dict):
            raise SourceError("wikipedia", "bad_response", "MCP tool returned no structured content")
        return res.structured_content


@dataclass
class WikiMatch:
    title: str
    pageid: int
    url: str
    extract: str
    confidence: str  # high | medium
    reason: str
    retrieved_at: str


class WikipediaSource:
    info = SourceInfo(
        id="wikipedia",
        name="Wikipedia (via AnimeVerse Wikipedia MCP server)",
        kind="mcp",
        base_url="stdio: python -m wikipedia_mcp → https://<lang>.wikipedia.org/w/api.php",
        auth="none",
        capabilities=Capabilities(people=True),
        rate_limit="Serial requests (MediaWiki API etiquette); 1 request / 0.2 s",
        attribution="Text from Wikipedia, CC BY-SA 4.0. Links point to the original articles.",
        policy_url="https://www.mediawiki.org/wiki/API:Etiquette",
        notes=[
            "Used as an encyclopaedic source, not as authority for structured metadata.",
            "Article matches are accepted only when the article text mentions the medium and a known title.",
        ],
    )

    def __init__(self, supervisor: McpSupervisor):
        self.mcp = supervisor
        self.on_result = None  # callback(provider, reachable, detail) set by the registry

    async def _call(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        try:
            out = await self.mcp.call_tool(tool, args)
        except SourceError as err:
            reachable = err.kind in ("not_found", "client_error")
            if self.on_result:
                self.on_result("wikipedia", reachable, None if reachable else f"{err.kind}: {err.message}")
            raise
        if self.on_result:
            self.on_result("wikipedia", True, None)
        return out

    @property
    def id(self) -> str:
        return "wikipedia"

    async def search(self, query: str, limit: int = 5) -> dict[str, Any]:
        return await self._call("search_wikipedia", {"query": query, "limit": limit})

    async def article(
        self, *, title: str | None = None, pageid: int | None = None, intro_only: bool = False, max_chars: int = 20000
    ) -> dict[str, Any]:
        args: dict[str, Any] = {"max_chars": max_chars, "intro_only": intro_only}
        if pageid is not None:
            args["pageid"] = pageid
        else:
            args["title"] = title
        return await self._call("get_wikipedia_article", args)

    async def related(self, pageid: int, limit: int = 15) -> dict[str, Any]:
        return await self._call("get_related_pages", {"pageid": pageid, "limit": limit})

    async def match_work(
        self, titles: list[str], media_word: str, creators: list[str], year: int | None
    ) -> WikiMatch | None:
        """Find the Wikipedia article about this work. Returns None rather than a doubtful match."""
        if not titles:
            return None
        main = titles[0]
        res = await self.search(f"{main} {media_word}", limit=6)
        best: tuple[float, WikiMatch] | None = None
        for hit in res.get("hits", []):
            if hit.get("is_disambiguation") or not hit.get("pageid"):
                continue
            extract = (hit.get("extract") or "").strip()
            low = extract.lower()
            head = re.sub(r"\s*\(.*?\)\s*$", "", hit.get("title", ""))
            title_score = best_similarity(head, titles)
            mentions_title = any(
                normalize_title(t) and normalize_title(t) in normalize_title(extract) for t in titles[:6]
            )
            mentions_medium = any(w in low for w in _MEDIUM_WORDS)
            if not mentions_medium or (title_score < 0.75 and not mentions_title):
                continue
            creator_hit = any(c and c.split()[-1].lower() in low for c in creators[:6])
            year_hit = bool(year and str(year) in extract)
            score = (
                title_score + (0.3 if creator_hit else 0) + (0.15 if year_hit else 0) + (0.1 if mentions_title else 0)
            )
            confidence = "high" if (creator_hit or year_hit) and title_score >= 0.75 else "medium"
            reasons = [f"title similarity {title_score:.2f}", "article mentions the medium"]
            if creator_hit:
                reasons.append("article names a credited creator")
            if year_hit:
                reasons.append(f"article mentions {year}")
            m = WikiMatch(
                title=hit["title"],
                pageid=int(hit["pageid"]),
                url=hit["url"],
                extract=extract,
                confidence=confidence,
                reason="; ".join(reasons),
                retrieved_at=(res.get("source") or {}).get("retrieved_at", ""),
            )
            if best is None or score > best[0]:
                best = (score, m)
        return best[1] if best else None

    async def match_person(self, name: str, known_works: list[str]) -> WikiMatch | None:
        """Accept a biography only if its intro mentions one of the person's known works."""
        if not name or not known_works:
            return None
        res = await self.search(name, limit=5)
        for hit in res.get("hits", []):
            if hit.get("is_disambiguation") or not hit.get("pageid"):
                continue
            if best_similarity(re.sub(r"\s*\(.*?\)\s*$", "", hit.get("title", "")), [name]) < 0.8:
                continue
            extract = hit.get("extract") or ""
            norm_extract = normalize_title(extract)
            work = next(
                (w for w in known_works[:15] if len(normalize_title(w)) > 3 and normalize_title(w) in norm_extract),
                None,
            )
            if work:
                return WikiMatch(
                    title=hit["title"],
                    pageid=int(hit["pageid"]),
                    url=hit["url"],
                    extract=extract,
                    confidence="high",
                    reason=f"article intro mentions '{work}'",
                    retrieved_at=(res.get("source") or {}).get("retrieved_at", ""),
                )
        return None

    async def health_check(self) -> None:
        await self.search("Anime", limit=1)
