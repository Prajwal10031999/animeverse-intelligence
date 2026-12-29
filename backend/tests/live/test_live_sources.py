"""LIVE tests: real AniList, Jikan, Kitsu, MangaDex and Wikipedia (through our MCP server).

Skipped unless ANIMEVERSE_LIVE_TESTS=1. A provider that is down or rate-limited makes its test fail with the
provider's own error — that is a real result, not something to hide.
"""

from __future__ import annotations

import asyncio

import pytest
from conftest import live

from animeverse.http import SafeHttpClient
from animeverse.sources.anilist import AniListAdapter
from animeverse.sources.jikan import JikanAdapter
from animeverse.sources.kitsu import KitsuAdapter
from animeverse.sources.mangadex import MangaDexAdapter
from animeverse.sources.wikipedia_mcp import McpSupervisor, WikipediaSource

pytestmark = [pytest.mark.anyio, pytest.mark.live, live]
UA = "AnimeVerseIntelligence/0.1 (live test suite) python-httpx"


@pytest.fixture
async def client():
    c = SafeHttpClient(None, UA)
    yield c
    await c.aclose()


async def test_live_anilist(client):
    a = AniListAdapter(client)
    res = await a.search("Frieren", "manga", 5)
    assert res and any("Frieren" in (r.titles.english or "") + r.titles.preferred for r in res)
    full = await a.get_entity("manga", res[0].provider_id)
    assert full.detail_level == "full" and full.staff
    berserk = await a.search("Berserk", None, 10)
    kinds = {r.media_type.value for r in berserk}
    assert kinds == {"anime", "manga"}  # the manga and its adaptations are distinct records


async def test_live_jikan(client):
    j = JikanAdapter(client)
    res = await j.search("Solo Leveling", "manga", 5)
    assert res
    full = await j.get_entity("manga", res[0].provider_id)
    assert full.titles.preferred and full.url.startswith("https://myanimelist.net/")


async def test_live_kitsu(client):
    k = KitsuAdapter(client)
    res = await k.search("Attack on Titan", "anime", 5)
    assert res
    assert any(r.cross_ids.mal for r in res), "expected mappings to provide MAL ids"


async def test_live_mangadex(client):
    m = MangaDexAdapter(client)
    res = await m.search("Omniscient Reader", None, 5)
    assert res
    assert all(r.cover_url is None for r in res)
    await m.health_check()


async def test_live_wikipedia_via_mcp(settings):
    sup = McpSupervisor(settings)
    sup.start()
    try:
        for _ in range(150):
            if sup.running:
                break
            await asyncio.sleep(0.1)
        assert sup.running, sup.last_error
        wiki = WikipediaSource(sup)
        res = await wiki.search("Berserk manga", limit=5)
        assert res["hits"]
        art = await wiki.article(pageid=res["hits"][0]["pageid"], max_chars=3000)
        assert art["url"].startswith("https://en.wikipedia.org/wiki/")
        m = await wiki.match_work(["Berserk"], "manga", ["Kentaro Miura"], 1989)
        assert m is not None and m.confidence in ("high", "medium")
    finally:
        await sup.stop()
