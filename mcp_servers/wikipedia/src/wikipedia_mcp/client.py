"""Async MediaWiki Action API client with validation, retries, rate limiting and caching.

Only `https://<lang>.wikipedia.org/w/api.php` is ever contacted. There is no way for a caller
to supply a URL, so the client cannot be abused as an open proxy.
"""

from __future__ import annotations

import asyncio
import email.utils
import json
import logging
import re
import time
from collections import OrderedDict
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

import httpx

from .config import Settings
from .errors import (
    InvalidInputError,
    MalformedResponseError,
    PageNotFoundError,
    RateLimitedError,
    UpstreamError,
    UpstreamTimeoutError,
)
from .models import (
    Article,
    ArticleSection,
    LanguageLink,
    PageMetadata,
    RelatedPage,
    RelatedPages,
    RevisionInfo,
    SearchHit,
    SearchResult,
    SourceInfo,
)

log = logging.getLogger("wikipedia_mcp.client")

_HOST_RE = re.compile(r"^[a-z]{2,3}\.wikipedia\.org$")
# Characters that MediaWiki never allows in titles, plus control characters.
_INVALID_TITLE_RE = re.compile(r"[#<>\[\]|{}\x00-\x1f\x7f]")
_SECTION_RE = re.compile(r"^(={2,6})\s*(.+?)\s*\1\s*$")
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}
_RETRYABLE_API_CODES = {"maxlag", "ratelimited", "readonly", "internal_api_error_DBQueryError"}
MAX_ARTICLE_CHARS = 100_000
MAX_SEARCH_LIMIT = 20
MAX_RELATED_LIMIT = 50


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def validate_query(query: str) -> str:
    if not isinstance(query, str):
        raise InvalidInputError("query must be a string")
    q = " ".join(query.split())
    if not q:
        raise InvalidInputError("query must not be empty")
    if len(q) > 300:
        raise InvalidInputError("query is too long (max 300 characters)")
    if re.search(r"[\x00-\x1f\x7f]", q):
        raise InvalidInputError("query contains control characters")
    return q


def validate_title(title: str) -> str:
    if not isinstance(title, str):
        raise InvalidInputError("title must be a string")
    t = " ".join(title.replace("_", " ").split())
    if not t:
        raise InvalidInputError("title must not be empty")
    if len(t) > 255:
        raise InvalidInputError("title is too long (max 255 characters)")
    if _INVALID_TITLE_RE.search(t):
        raise InvalidInputError(
            "title contains characters that are not allowed in Wikipedia titles (# < > [ ] | { })"
        )
    return t


def validate_pageid(pageid: int) -> int:
    if isinstance(pageid, bool) or not isinstance(pageid, int) or pageid <= 0 or pageid > 2**31:
        raise InvalidInputError("pageid must be a positive integer")
    return pageid


def split_sections(text: str) -> list[ArticleSection]:
    """Split a plain-text extract (exsectionformat=wiki) into sections."""
    sections: list[ArticleSection] = []
    current_title, current_level, buf = "Introduction", 1, []
    for line in text.splitlines():
        m = _SECTION_RE.match(line.strip())
        if m:
            body = "\n".join(buf).strip()
            if body or current_title != "Introduction":
                sections.append(ArticleSection(title=current_title, level=current_level, text=body))
            current_title, current_level, buf = m.group(2), len(m.group(1)), []
        else:
            buf.append(line)
    body = "\n".join(buf).strip()
    if body or not sections:
        sections.append(ArticleSection(title=current_title, level=current_level, text=body))
    return sections


class _TTLCache:
    def __init__(self, max_entries: int, ttl: float):
        self._data: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self.max_entries, self.ttl = max_entries, ttl

    def get(self, key: str) -> Any | None:
        item = self._data.get(key)
        if item is None:
            return None
        expires, value = item
        if expires < time.monotonic():
            self._data.pop(key, None)
            return None
        self._data.move_to_end(key)
        return value

    def set(self, key: str, value: Any) -> None:
        self._data[key] = (time.monotonic() + self.ttl, value)
        self._data.move_to_end(key)
        while len(self._data) > self.max_entries:
            self._data.popitem(last=False)


class WikipediaClient:
    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep=asyncio.sleep,
    ):
        self.settings = settings or Settings.from_env()
        self._transport = transport
        self._client: httpx.AsyncClient | None = None
        self._lock = asyncio.Lock()
        self._last_request = 0.0
        self._cache = _TTLCache(self.settings.cache_max_entries, self.settings.cache_ttl_seconds)
        self._sleep = sleep

    # ------------------------------------------------------------------ plumbing
    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                transport=self._transport,
                timeout=httpx.Timeout(self.settings.timeout_seconds),
                follow_redirects=False,
                headers={
                    "User-Agent": self.settings.user_agent,
                    "Accept": "application/json",
                    "Accept-Encoding": "gzip",
                },
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    @staticmethod
    def api_url(lang: str) -> str:
        host = f"{lang}.wikipedia.org"
        if not _HOST_RE.match(host):  # defence in depth; lang is already validated
            raise InvalidInputError("invalid language host")
        return f"https://{host}/w/api.php"

    @staticmethod
    def page_url(lang: str, title: str) -> str:
        return f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'), safe=':/()_,-.')}"

    def _source(self, lang: str, cached: bool) -> SourceInfo:
        return SourceInfo(api=self.api_url(lang), language=lang, retrieved_at=utc_now(), cached=cached)

    @staticmethod
    def _retry_after(resp: httpx.Response) -> float | None:
        raw = resp.headers.get("Retry-After")
        if not raw:
            return None
        try:
            return max(0.0, float(raw))
        except ValueError:
            parsed = email.utils.parsedate_to_datetime(raw)
            if parsed is None:
                return None
            return max(0.0, (parsed - datetime.now(UTC)).total_seconds())

    async def _get(self, lang: str, params: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """GET the API with retries; returns (json, from_cache)."""
        full = {"action": "query", "format": "json", "formatversion": "2", **params}
        key = lang + "|" + json.dumps(full, sort_keys=True)
        cached = self._cache.get(key)
        if cached is not None:
            return cached, True
        url = self.api_url(lang)
        attempt = 0
        while True:
            attempt += 1
            async with self._lock:  # serial requests, as asked by API:Etiquette
                wait = self.settings.min_interval_seconds - (time.monotonic() - self._last_request)
                if wait > 0:
                    await self._sleep(wait)
                try:
                    data, delay = await self._fetch_once(url, full)
                finally:
                    self._last_request = time.monotonic()
            if data is not None:
                self._cache.set(key, data)
                return data, False
            if attempt > self.settings.max_retries:
                raise delay  # type: ignore[misc]  # an exception instance
            backoff = min(30.0, max(getattr(delay, "retry_after", 0.0) or 0.0, 0.5 * (2 ** (attempt - 1))))
            log.info("wikipedia retry %s after %.1fs", attempt, backoff)
            await self._sleep(backoff)

    async def _fetch_once(self, url: str, params: dict[str, Any]):
        """Returns (data, None) on success or (None, retryable_exception). Raises non-retryable errors."""
        try:
            async with self._http().stream("GET", url, params=params) as resp:
                if 300 <= resp.status_code < 400:
                    raise UpstreamError(
                        f"Wikipedia answered with an unexpected redirect ({resp.status_code})"
                    )
                if resp.status_code in _RETRYABLE_STATUS:
                    err: UpstreamError = (
                        RateLimitedError("Wikipedia rate limit reached; try again later")
                        if resp.status_code == 429
                        else UpstreamError(f"Wikipedia is unavailable (HTTP {resp.status_code})")
                    )
                    err.retry_after = self._retry_after(resp)  # type: ignore[attr-defined]
                    return None, err
                if resp.status_code >= 400:
                    raise UpstreamError(f"Wikipedia rejected the request (HTTP {resp.status_code})")
                body = bytearray()
                async for chunk in resp.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > self.settings.max_response_bytes:
                        raise UpstreamError("Wikipedia response exceeded the size limit")
        except httpx.TimeoutException:
            return None, UpstreamTimeoutError("Wikipedia did not respond in time")
        except httpx.TransportError as exc:
            return None, UpstreamError(f"Could not reach Wikipedia ({type(exc).__name__})")
        try:
            data = json.loads(bytes(body))
        except ValueError:
            raise MalformedResponseError("Wikipedia returned a response that is not valid JSON") from None
        if not isinstance(data, dict):
            raise MalformedResponseError("Wikipedia returned an unexpected response shape")
        if "error" in data:
            code = str((data.get("error") or {}).get("code", "unknown"))
            info = str((data.get("error") or {}).get("info", ""))[:200]
            if code in _RETRYABLE_API_CODES:
                return None, UpstreamError(f"Wikipedia temporarily refused the request ({code})")
            raise UpstreamError(f"Wikipedia API error '{code}': {info}")
        return data, None

    @staticmethod
    def _pages(data: dict[str, Any]) -> list[dict[str, Any]]:
        query = data.get("query")
        if query is None:
            return []
        if not isinstance(query, dict):
            raise MalformedResponseError("Wikipedia response has an unexpected 'query' shape")
        pages = query.get("pages", [])
        if not isinstance(pages, list) or not all(isinstance(p, dict) for p in pages):
            raise MalformedResponseError("Wikipedia response has an unexpected 'pages' shape")
        return pages

    def _page_selector(self, title: str | None, pageid: int | None) -> dict[str, Any]:
        if (title is None) == (pageid is None):
            raise InvalidInputError("Provide exactly one of 'title' or 'pageid'")
        if pageid is not None:
            return {"pageids": str(validate_pageid(pageid))}
        return {"titles": validate_title(title or "")}

    def _single_page(self, data: dict[str, Any], what: str) -> dict[str, Any]:
        pages = self._pages(data)
        if not pages:
            raise PageNotFoundError(f"No Wikipedia page found for {what}")
        page = pages[0]
        if page.get("invalid"):
            raise InvalidInputError(f"Invalid Wikipedia title: {page.get('invalidreason', 'invalid title')}")
        if page.get("missing") or "pageid" not in page:
            raise PageNotFoundError(f"No Wikipedia article exists for {what}")
        if not isinstance(page.get("pageid"), int):
            raise MalformedResponseError("Wikipedia page has no numeric page id")
        return page

    @staticmethod
    def _redirect_from(data: dict[str, Any]) -> str | None:
        redirects = (data.get("query") or {}).get("redirects") or []
        if redirects and isinstance(redirects[0], dict):
            return redirects[0].get("from")
        return None

    # ------------------------------------------------------------------ tools
    async def search(self, query: str, limit: int = 5, language: str | None = None) -> SearchResult:
        q = validate_query(query)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_SEARCH_LIMIT:
            raise InvalidInputError(f"limit must be between 1 and {MAX_SEARCH_LIMIT}")
        lang = self.settings.validate_language(language)
        data, cached = await self._get(
            lang,
            {
                "generator": "search",
                "gsrsearch": q,
                "gsrlimit": str(limit),
                "gsrnamespace": "0",
                "prop": "extracts|info|pageprops",
                "exintro": "1",
                "explaintext": "1",
                "exchars": "400",
                "exlimit": "max",
                "inprop": "url",
                "ppprop": "disambiguation",
                "redirects": "1",
            },
        )
        hits = []
        for page in self._pages(data):
            if "pageid" not in page or "title" not in page:
                continue
            hits.append(
                SearchHit(
                    title=str(page["title"]),
                    pageid=page.get("pageid"),
                    extract=(page.get("extract") or None),
                    url=page.get("fullurl") or self.page_url(lang, str(page["title"])),
                    is_disambiguation="disambiguation" in (page.get("pageprops") or {}),
                    rank=int(page.get("index", 999)),
                )
            )
        hits.sort(key=lambda h: h.rank)
        for i, h in enumerate(hits, start=1):
            h.rank = i
        return SearchResult(query=q, hits=hits, source=self._source(lang, cached))

    async def get_article(
        self,
        title: str | None = None,
        pageid: int | None = None,
        language: str | None = None,
        max_chars: int = 20_000,
        intro_only: bool = False,
    ) -> Article:
        if (
            isinstance(max_chars, bool)
            or not isinstance(max_chars, int)
            or not 200 <= max_chars <= MAX_ARTICLE_CHARS
        ):
            raise InvalidInputError(f"max_chars must be between 200 and {MAX_ARTICLE_CHARS}")
        lang = self.settings.validate_language(language)
        selector = self._page_selector(title, pageid)
        params = {
            **selector,
            "prop": "extracts|info|pageprops|revisions",
            "explaintext": "1",
            "exsectionformat": "wiki",
            "inprop": "url",
            "ppprop": "disambiguation",
            "rvprop": "ids|timestamp",
            "redirects": "1",
        }
        if intro_only:
            params["exintro"] = "1"
        data, cached = await self._get(lang, params)
        page = self._single_page(data, f"'{title}'" if title else f"page id {pageid}")
        text = page.get("extract")
        if not isinstance(text, str):
            text = ""
        total = len(text)
        truncated = total > max_chars
        clipped = text[:max_chars]
        revs = page.get("revisions") or [{}]
        rev = revs[0] if isinstance(revs[0], dict) else {}
        return Article(
            title=str(page["title"]),
            pageid=page["pageid"],
            url=page.get("fullurl") or self.page_url(lang, str(page["title"])),
            extract=clipped,
            truncated=truncated,
            total_chars=total,
            sections=split_sections(clipped),
            is_disambiguation="disambiguation" in (page.get("pageprops") or {}),
            redirected_from=self._redirect_from(data),
            revision=RevisionInfo(
                revid=rev.get("revid") or page.get("lastrevid"), timestamp=rev.get("timestamp")
            ),
            last_touched=page.get("touched"),
            source=self._source(lang, cached),
        )

    async def get_related_pages(
        self,
        title: str | None = None,
        pageid: int | None = None,
        limit: int = 10,
        language: str | None = None,
    ) -> RelatedPages:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_RELATED_LIMIT:
            raise InvalidInputError(f"limit must be between 1 and {MAX_RELATED_LIMIT}")
        lang = self.settings.validate_language(language)
        selector = self._page_selector(title, pageid)
        # Resolve the page first so missing pages produce a clear error.
        base, _ = await self._get(lang, {**selector, "prop": "info", "inprop": "url", "redirects": "1"})
        page = self._single_page(base, f"'{title}'" if title else f"page id {pageid}")
        data, cached = await self._get(
            lang,
            {
                "pageids": str(page["pageid"]),
                "generator": "links",
                "gplnamespace": "0",
                "gpllimit": str(limit),
                "prop": "extracts|info",
                "exintro": "1",
                "explaintext": "1",
                "exchars": "200",
                "exlimit": "max",
                "inprop": "url",
            },
        )
        pages = []
        for p in self._pages(data):
            if "title" not in p:
                continue
            pages.append(
                RelatedPage(
                    title=str(p["title"]),
                    pageid=p.get("pageid"),
                    extract=(p.get("extract") or None) if not p.get("missing") else None,
                    url=p.get("fullurl") or self.page_url(lang, str(p["title"])),
                )
            )
        return RelatedPages(
            title=str(page["title"]),
            pageid=page["pageid"],
            pages=pages[:limit],
            source=self._source(lang, cached),
        )

    async def get_page_metadata(
        self, title: str | None = None, pageid: int | None = None, language: str | None = None
    ) -> PageMetadata:
        lang = self.settings.validate_language(language)
        selector = self._page_selector(title, pageid)
        data, cached = await self._get(
            lang,
            {
                **selector,
                "prop": "info|categories|langlinks|pageprops|revisions",
                "inprop": "url",
                "cllimit": "50",
                "clshow": "!hidden",
                "lllimit": "50",
                "llprop": "url",
                "ppprop": "disambiguation",
                "rvprop": "ids|timestamp",
                "redirects": "1",
            },
        )
        page = self._single_page(data, f"'{title}'" if title else f"page id {pageid}")
        revs = page.get("revisions") or [{}]
        rev = revs[0] if isinstance(revs[0], dict) else {}
        cats = [
            str(c.get("title", "")).split(":", 1)[-1]
            for c in page.get("categories") or []
            if isinstance(c, dict)
        ]
        links = [
            LanguageLink(language=str(ll.get("lang")), title=str(ll.get("title")), url=ll.get("url"))
            for ll in page.get("langlinks") or []
            if isinstance(ll, dict) and ll.get("lang")
        ]
        return PageMetadata(
            title=str(page["title"]),
            pageid=page["pageid"],
            url=page.get("fullurl") or self.page_url(lang, str(page["title"])),
            length=page.get("length"),
            last_touched=page.get("touched"),
            revision=RevisionInfo(
                revid=rev.get("revid") or page.get("lastrevid"), timestamp=rev.get("timestamp")
            ),
            categories=[c for c in cats if c],
            language_links=links,
            is_disambiguation="disambiguation" in (page.get("pageprops") or {}),
            source=self._source(lang, cached),
        )
