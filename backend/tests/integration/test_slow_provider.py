"""Regression test for the first real-world run (2026-10-31): Jikan never answered, and the search page stayed on
"Loading" for minutes because the search waited for every provider. A hanging provider must now be cut off
by the per-provider budget, the other sources' results must be returned, and the next search must skip the
hanging provider immediately (cool-down) instead of waiting again."""

from __future__ import annotations

import asyncio
import time

import httpx
from fixtures.synthetic_providers import handler as synthetic


def hanging_jikan_transport(calls: list[str]) -> httpx.MockTransport:
    async def handle(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.jikan.moe":
            calls.append(str(request.url))
            await asyncio.sleep(60)  # never answers within the budget
        return synthetic(request)

    return httpx.MockTransport(handle)


def test_hanging_provider_does_not_block_search(make_client, monkeypatch):
    from animeverse.services import search as search_mod

    monkeypatch.setattr(search_mod, "SEARCH_BUDGET", 0.6)
    calls: list[str] = []
    c = make_client(transport_=hanging_jikan_transport(calls))

    t0 = time.monotonic()
    data = c.get("/api/v1/search", params={"q": "Frieren"}).json()
    first = time.monotonic() - t0
    assert first < 5, f"search took {first:.1f}s - it must not wait for the hanging provider"
    statuses = {s["provider"]: s for s in data["provider_status"]}
    assert statuses["jikan"]["status"] == "error"
    assert statuses["jikan"]["error"]["kind"] == "timeout"
    assert statuses["anilist"]["status"] == "ok"
    assert data["results"], "results from the sources that did answer must be shown"

    # Second search: Jikan is in its cool-down, so it is skipped without a network call.
    n = len(calls)
    t0 = time.monotonic()
    data2 = c.get("/api/v1/search", params={"q": "Berserk"}).json()
    assert time.monotonic() - t0 < 2
    assert len(calls) == n, "a provider in cool-down must not be called again"
    j = next(s for s in data2["provider_status"] if s["provider"] == "jikan")
    assert "skipped" in j["error"]["message"]


def test_fast_mode_asks_only_anilist(make_client):
    c = make_client()
    data = c.get("/api/v1/search", params={"q": "Berserk", "fast": "1", "record": "0"}).json()
    assert [s["provider"] for s in data["provider_status"] if s["status"] != "disabled"] == ["anilist"]
    assert data["results"]
    assert c.get("/api/v1/search/history").json()["history"] == []


def test_manual_check_bypasses_cool_down(make_client, monkeypatch):
    from animeverse.services import search as search_mod
    from animeverse.sources import registry as registry_mod

    monkeypatch.setattr(search_mod, "SEARCH_BUDGET", 0.5)
    monkeypatch.setattr(registry_mod, "CHECK_BUDGET", 0.5)
    calls: list[str] = []
    c = make_client(transport_=hanging_jikan_transport(calls))
    c.get("/api/v1/search", params={"q": "Frieren"})
    n = len(calls)
    # "Check connection now" makes a real request even during the cool-down, and is itself time-limited.
    t0 = time.monotonic()
    r = c.post("/api/v1/sources/jikan/check").json()
    assert time.monotonic() - t0 < 5
    assert len(calls) > n
    assert r["state"] == "temporarily_unavailable"


def test_title_page_does_not_wait_for_hanging_provider(make_client, monkeypatch):
    from animeverse.services import entities as entities_mod

    monkeypatch.setattr(entities_mod, "SECONDARY_BUDGET", 0.6)
    c = make_client(transport_=hanging_jikan_transport([]))
    t0 = time.monotonic()
    r = c.get("/api/v1/entities/anilist:manga:30002")
    assert r.status_code == 200
    assert time.monotonic() - t0 < 5
    b = r.json()
    assert b["titles"]["preferred"] == "Berserk"
    j = next(s for s in b["provider_status"] if s["provider"] == "jikan")
    assert j["status"] == "error"
