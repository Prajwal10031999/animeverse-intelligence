"""Outbound HTTP for provider adapters.

Guarantees:
* Only HTTPS URLs on a provider's allow-listed hosts are requested (SSRF protection). Redirects are followed
  manually and only to allow-listed hosts.
* Explicit timeouts, bounded retries with exponential back-off, `Retry-After` respected (long waits are not
  slept through; they surface as `rate_limited`).
* Non-recoverable 4xx errors are not retried.
* Per-provider serial rate limiting (min interval + per-minute window). No parallel requests to one provider.
* Response bodies capped at 5 MB.
* Successful JSON responses cached in SQLite with a per-provider TTL.
"""

from __future__ import annotations

import asyncio
import email.utils
import hashlib
import json
import logging
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urljoin

import httpx

from .db import Database, utc_now

log = logging.getLogger(__name__)
MAX_BODY_BYTES = 5_000_000
MAX_CACHE_BODY = 2_000_000
MAX_INLINE_WAIT = 12.0
COOLDOWN_SECONDS = 90.0  # skip a provider this long after it timed out / was unreachable


class SourceError(Exception):
    """An anticipated provider failure. `kind` drives UI messaging and health states."""

    def __init__(self, provider: str, kind: str, message: str, status: int | None = None):
        super().__init__(f"{provider}: {message}")
        self.provider, self.kind, self.message, self.status = provider, kind, message, status

    def public(self) -> dict[str, Any]:
        return {"provider": self.provider, "kind": self.kind, "message": self.message}


@dataclass
class ProviderPolicy:
    name: str
    allowed_hosts: frozenset[str]
    min_interval: float
    per_minute: int
    cache_ttl: int
    timeout: float = 12.0
    max_retries: int = 2
    extra_headers: dict[str, str] = field(default_factory=dict)


POLICIES: dict[str, ProviderPolicy] = {
    "anilist": ProviderPolicy("anilist", frozenset({"graphql.anilist.co"}), 0.75, 80, 6 * 3600),
    "jikan": ProviderPolicy("jikan", frozenset({"api.jikan.moe"}), 0.4, 55, 24 * 3600),
    "kitsu": ProviderPolicy(
        "kitsu",
        frozenset({"kitsu.io", "kitsu.app"}),
        0.5,
        100,
        12 * 3600,
        extra_headers={"Accept": "application/vnd.api+json"},
    ),
    "mangadex": ProviderPolicy("mangadex", frozenset({"api.mangadex.org"}), 0.25, 200, 6 * 3600),
    "anthropic": ProviderPolicy(
        "anthropic", frozenset({"api.anthropic.com"}), 0.0, 1000, 0, timeout=90.0, max_retries=1
    ),
}


@dataclass
class FetchResult:
    data: Any
    status: int
    url: str
    retrieved_at: str
    cached: bool


class _Limiter:
    def __init__(self, min_interval: float, per_minute: int):
        self.min_interval, self.per_minute = min_interval, per_minute
        self.lock = asyncio.Lock()
        self.last = 0.0
        self.window: deque[float] = deque()

    async def wait(self, sleep: Callable) -> None:
        now = time.monotonic()
        while self.window and now - self.window[0] > 60:
            self.window.popleft()
        delay = max(0.0, self.min_interval - (now - self.last))
        if len(self.window) >= self.per_minute:
            delay = max(delay, 60 - (now - self.window[0]))
        if delay > 0:
            await sleep(delay)
        self.last = time.monotonic()
        self.window.append(self.last)


def _retry_after(resp: httpx.Response) -> float | None:
    raw = resp.headers.get("Retry-After")
    if not raw:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        try:
            dt = email.utils.parsedate_to_datetime(raw)
        except (TypeError, ValueError):
            return None
        return max(0.0, (dt - datetime.now(UTC)).total_seconds()) if dt else None


class SafeHttpClient:
    def __init__(
        self,
        db: Database | None,
        user_agent: str,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable = asyncio.sleep,
        policies: dict[str, ProviderPolicy] | None = None,
    ):
        self.db = db
        self.user_agent = user_agent
        self.policies = policies or POLICIES
        self._limiters = {n: _Limiter(p.min_interval, p.per_minute) for n, p in self.policies.items()}
        self._sleep = sleep
        self._client = httpx.AsyncClient(
            transport=transport, follow_redirects=False, headers={"User-Agent": user_agent}
        )
        # Called after every real (non-cached) network outcome: (provider, reachable, detail)
        self.on_network_result: Callable[[str, bool, str | None], None] | None = None
        # Cool-down ("circuit breaker"): after a provider times out or cannot be reached, interactive requests
        # skip it for COOLDOWN_SECONDS instead of making every search wait for it again.
        self._down_until: dict[str, float] = {}
        self._clock: Callable[[], float] = time.monotonic

    def trip(self, provider: str, seconds: float | None = None) -> None:
        """Start a cool-down for a provider that just failed to answer in time."""
        self._down_until[provider] = self._clock() + (COOLDOWN_SECONDS if seconds is None else seconds)

    def reset(self, provider: str) -> None:
        self._down_until.pop(provider, None)

    def cooling_down(self, provider: str) -> float:
        """Seconds left in the provider's cool-down (0 when it may be called)."""
        left = self._down_until.get(provider, 0.0) - self._clock()
        return left if left > 0 else 0.0

    def _notify(self, provider: str, ok: bool, detail: str | None) -> None:
        if self.on_network_result is not None:
            try:
                self.on_network_result(provider, ok, detail)
            except Exception:  # noqa: BLE001 - health bookkeeping must never break a request
                log.exception("health callback failed")

    async def aclose(self) -> None:
        await self._client.aclose()

    # ------------------------------------------------------------------ validation
    def check_url(self, provider: str, url: str) -> httpx.URL:
        policy = self.policies.get(provider)
        if policy is None:
            raise SourceError(provider, "configuration", "unknown provider")
        try:
            u = httpx.URL(url)
        except (httpx.InvalidURL, TypeError):
            raise SourceError(provider, "configuration", "invalid URL") from None
        if u.scheme != "https" or u.host not in policy.allowed_hosts or u.userinfo:
            raise SourceError(provider, "blocked", f"destination {u.host!r} is not an approved host for {provider}")
        if u.port not in (None, 443):
            raise SourceError(provider, "blocked", "non-standard port is not allowed")
        return u

    @staticmethod
    def cache_key(method: str, url: str, params: dict | None, body: Any) -> str:
        raw = json.dumps([method, url, sorted((params or {}).items()), body], sort_keys=True, default=str)
        return hashlib.sha256(raw.encode()).hexdigest()

    def _cache_get(self, key: str) -> tuple[Any, str] | None:
        if self.db is None:
            return None
        row = self.db.one("SELECT body, retrieved_at, expires_at FROM api_cache WHERE cache_key = ?", (key,))
        if row is None or row["expires_at"] < time.time():
            return None
        try:
            return json.loads(row["body"]), row["retrieved_at"]
        except ValueError:
            return None

    def _cache_put(
        self, key: str, provider: str, url: str, status: int, body: str, retrieved_at: str, ttl: int
    ) -> None:
        if self.db is None or ttl <= 0 or len(body) > MAX_CACHE_BODY:
            return
        self.db.execute(
            "INSERT OR REPLACE INTO api_cache(cache_key, provider, url, status_code, body, retrieved_at, expires_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (key, provider, url, status, body, retrieved_at, time.time() + ttl),
        )

    def purge_expired_cache(self) -> int:
        if self.db is None:
            return 0
        return self.db.execute("DELETE FROM api_cache WHERE expires_at < ?", (time.time(),)).rowcount

    # ------------------------------------------------------------------ request
    async def request_json(
        self,
        provider: str,
        method: str,
        url: str,
        *,
        params: dict | None = None,
        json_body: Any = None,
        headers: dict[str, str] | None = None,
        use_cache: bool = True,
        not_found_ok: bool = False,
    ) -> FetchResult:
        policy = self.policies[provider]
        self.check_url(provider, url)
        key = self.cache_key(method, url, params, json_body)
        if use_cache:
            hit = self._cache_get(key)
            if hit is not None:
                return FetchResult(hit[0], 200, url, hit[1], True)

        left = self.cooling_down(provider)
        if left:
            raise SourceError(
                provider,
                "unavailable",
                f"skipped: it did not respond a moment ago (trying again in {int(left) + 1} s)",
            )
        hdrs = {"Accept": "application/json", **policy.extra_headers, **(headers or {})}
        try:
            result = await self._request_with_retries(
                provider, policy, method, url, params, json_body, hdrs, not_found_ok, key, use_cache
            )
        except SourceError as err:
            if err.kind in ("timeout", "unavailable"):
                self.trip(provider)
            reachable = err.kind in ("not_found", "client_error", "query_error")
            self._notify(provider, reachable, None if reachable else f"{err.kind}: {err.message}")
            raise
        self._notify(provider, True, None)
        return result

    async def _request_with_retries(
        self, provider, policy, method, url, params, json_body, hdrs, not_found_ok, key, use_cache
    ) -> FetchResult:
        attempt = 0
        while True:
            attempt += 1
            async with self._limiters[provider].lock:
                await self._limiters[provider].wait(self._sleep)
                outcome = await self._send(provider, policy, method, url, params, json_body, hdrs, not_found_ok)
            if isinstance(outcome, FetchResult):
                if use_cache and outcome.status == 200:
                    self._cache_put(
                        key,
                        provider,
                        url,
                        outcome.status,
                        json.dumps(outcome.data),
                        outcome.retrieved_at,
                        policy.cache_ttl,
                    )
                return outcome
            err, wait = outcome
            if attempt > policy.max_retries or err.kind == "timeout":
                raise err
            backoff = min(MAX_INLINE_WAIT, max(wait or 0.0, 0.75 * (2 ** (attempt - 1))))
            if wait is not None and wait > MAX_INLINE_WAIT:
                raise err  # do not keep the user waiting for a long upstream cooldown
            log.info("%s retry %d in %.1fs (%s)", provider, attempt, backoff, err.kind)
            await self._sleep(backoff)

    async def _send(self, provider, policy, method, url, params, json_body, hdrs, not_found_ok):
        current = url
        for _hop in range(4):
            self.check_url(provider, current)
            try:
                async with self._client.stream(
                    method, current, params=params, json=json_body, headers=hdrs, timeout=policy.timeout
                ) as resp:
                    status = resp.status_code
                    if status in (301, 302, 303, 307, 308):
                        loc = resp.headers.get("Location")
                        if not loc:
                            raise SourceError(provider, "bad_response", "redirect without location")
                        current = urljoin(current, loc)
                        params = None if "?" in loc else params
                        continue
                    if status == 429:
                        return (
                            SourceError(provider, "rate_limited", "rate limit reached, try again shortly", 429),
                            _retry_after(resp),
                        )
                    if status in (500, 502, 503, 504):
                        return (
                            SourceError(provider, "unavailable", f"service unavailable (HTTP {status})", status),
                            _retry_after(resp),
                        )
                    body = bytearray()
                    async for chunk in resp.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > MAX_BODY_BYTES:
                            raise SourceError(provider, "bad_response", "response exceeded the size limit")
            except httpx.TimeoutException:
                return SourceError(provider, "timeout", "request timed out"), None
            except httpx.TransportError as exc:
                return SourceError(provider, "unavailable", f"could not connect ({type(exc).__name__})"), None
            try:
                data = json.loads(bytes(body)) if body else None
            except ValueError:
                raise SourceError(provider, "bad_response", "response was not valid JSON", status) from None
            if status == 404 and not_found_ok:
                return FetchResult(None, 404, current, utc_now(), False)
            if status == 404:
                raise SourceError(provider, "not_found", "record not found", 404)
            if status in (401, 403):
                raise SourceError(provider, "auth", f"access denied (HTTP {status})", status)
            if status == 529:
                return SourceError(provider, "unavailable", "service overloaded (HTTP 529)", status), None
            structured_error = isinstance(data, dict) and (
                (provider == "anilist" and "errors" in data) or (provider == "anthropic" and "error" in data)
            )
            if status >= 400 and not structured_error:
                raise SourceError(provider, "client_error", f"request rejected (HTTP {status})", status)
            return FetchResult(data, status, current, utc_now(), False)
        raise SourceError(provider, "bad_response", "too many redirects")


async def within_budget(http: SafeHttpClient, provider: str, seconds: float, factory):
    """Await `factory()` but give up after `seconds`: the caller shows what the other sources returned.

    A provider that blows its budget also enters its cool-down, so the next search does not wait for it again.
    """
    try:
        return await asyncio.wait_for(factory(), timeout=seconds)
    except TimeoutError:
        http.trip(provider)
        raise SourceError(provider, "timeout", f"no answer within {seconds:.0f} s") from None

