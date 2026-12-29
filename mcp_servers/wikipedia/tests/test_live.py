"""Live tests against the real Wikipedia API. Run with ANIMEVERSE_LIVE_TESTS=1."""

from __future__ import annotations

import pytest
from conftest import live

from wikipedia_mcp.client import WikipediaClient
from wikipedia_mcp.errors import PageNotFoundError

pytestmark = [pytest.mark.anyio, pytest.mark.live, live]


async def test_live_search_and_article():
    client = WikipediaClient()
    try:
        res = await client.search("Berserk manga Kentaro Miura", limit=5)
        assert res.hits
        assert any("Berserk" in h.title for h in res.hits)
        art = await client.get_article(title=res.hits[0].title, max_chars=5000)
        assert art.pageid > 0 and art.url.startswith("https://en.wikipedia.org/wiki/")
        assert art.revision.revid
    finally:
        await client.aclose()


async def test_live_missing_page():
    client = WikipediaClient()
    try:
        with pytest.raises(PageNotFoundError):
            await client.get_article(title="Zzqx nonexistent animeverse test page 98765")
    finally:
        await client.aclose()


async def test_live_metadata_and_related():
    client = WikipediaClient()
    try:
        meta = await client.get_page_metadata(title="Frieren")
        assert meta.pageid > 0
        rel = await client.get_related_pages(pageid=meta.pageid, limit=5)
        assert rel.pages
    finally:
        await client.aclose()
