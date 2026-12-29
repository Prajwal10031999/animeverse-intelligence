from __future__ import annotations

import httpx
import pytest
from conftest import page_berserk

from wikipedia_mcp.client import split_sections
from wikipedia_mcp.errors import (
    InvalidInputError,
    MalformedResponseError,
    PageNotFoundError,
    RateLimitedError,
    UpstreamError,
    UpstreamTimeoutError,
)

pytestmark = pytest.mark.anyio


async def test_search_orders_hits_and_flags_disambiguation(make_client):
    client, rec = make_client()
    result = await client.search("Berserk", limit=5)
    assert [h.title for h in result.hits] == ["Berserk (manga)", "Berserk"]
    assert result.hits[0].rank == 1 and not result.hits[0].is_disambiguation
    assert result.hits[1].is_disambiguation
    assert result.source.language == "en" and result.source.cached is False
    req = rec.requests[0]
    assert req.url.host == "en.wikipedia.org" and req.url.path == "/w/api.php"
    assert req.url.params["gsrlimit"] == "5"
    assert req.headers["User-Agent"].startswith("AnimeVerseIntelligence-WikipediaMCP/")


async def test_search_empty_result(make_client):
    client, _ = make_client()
    result = await client.search("nothingmatchesthis")
    assert result.hits == []


@pytest.mark.parametrize("query", ["", "   ", "x" * 301, "bad\x00query"])
async def test_search_rejects_invalid_query(make_client, query):
    client, rec = make_client()
    with pytest.raises(InvalidInputError):
        await client.search(query)
    assert rec.requests == []


@pytest.mark.parametrize("limit", [0, 21, True, "5"])
async def test_search_rejects_invalid_limit(make_client, limit):
    client, _ = make_client()
    with pytest.raises(InvalidInputError):
        await client.search("Berserk", limit=limit)


@pytest.mark.parametrize("lang", ["xx", "EN-us", "../evil", "en.evil.com"])
async def test_language_is_allow_listed(make_client, lang):
    client, rec = make_client()
    with pytest.raises(InvalidInputError):
        await client.search("Berserk", language=lang)
    assert rec.requests == []


async def test_other_language_changes_host(make_client):
    client, rec = make_client()
    await client.search("ベルセルク", language="ja")
    assert rec.requests[0].url.host == "ja.wikipedia.org"


async def test_get_article_sections_and_revision(make_client):
    client, _ = make_client()
    art = await client.get_article(title="Berserk (manga)")
    assert art.pageid == 1188452
    assert art.url == "https://en.wikipedia.org/wiki/Berserk_(manga)"
    assert [s.title for s in art.sections] == ["Introduction", "Plot", "Golden Age", "Media"]
    assert art.sections[2].level == 3
    assert art.revision.revid == 123456789 and art.revision.timestamp == "2026-09-30T08:00:00Z"
    assert art.truncated is False and art.total_chars == len(art.extract)


async def test_get_article_truncates(make_client):
    client, _ = make_client()
    art = await client.get_article(title="Berserk (manga)", max_chars=200)
    assert art.truncated is True and len(art.extract) == 200 and art.total_chars > 200


async def test_get_article_reports_redirect(make_client):
    client, _ = make_client()
    art = await client.get_article(title="Berserk manga")
    assert art.redirected_from == "Berserk manga" and art.title == "Berserk (manga)"


async def test_get_article_missing_page(make_client):
    client, _ = make_client()
    with pytest.raises(PageNotFoundError):
        await client.get_article(title="Does Not Exist Page")


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"title": "A", "pageid": 1},
        {"title": "a|b"},
        {"title": "a#b"},
        {"pageid": 0},
        {"pageid": -5},
        {"title": "x", "max_chars": 10},
    ],
)
async def test_get_article_input_validation(make_client, kwargs):
    client, rec = make_client()
    with pytest.raises(InvalidInputError):
        await client.get_article(**kwargs)
    assert rec.requests == []


async def test_invalid_title_reported_by_api(make_client):
    def handler(_req):
        return httpx.Response(
            200, json={"query": {"pages": [{"title": "x", "invalid": True, "invalidreason": "bad title"}]}}
        )

    client, _ = make_client(handler)
    with pytest.raises(InvalidInputError):
        await client.get_article(title="x")


async def test_malformed_json(make_client):
    client, _ = make_client(lambda r: httpx.Response(200, content=b"<html>not json</html>"))
    with pytest.raises(MalformedResponseError):
        await client.search("Berserk")


async def test_malformed_shape(make_client):
    client, _ = make_client(lambda r: httpx.Response(200, json={"query": {"pages": "nope"}}))
    with pytest.raises(MalformedResponseError):
        await client.search("Berserk")


async def test_rate_limit_retries_then_succeeds(make_client):
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(200, json={"query": {"pages": [page_berserk()]}})

    client, rec = make_client(handler)
    art = await client.get_article(title="Berserk (manga)")
    assert art.pageid == 1188452 and len(rec.requests) == 2


async def test_rate_limit_exhausted(make_client):
    client, rec = make_client(lambda r: httpx.Response(429), max_retries=2)
    with pytest.raises(RateLimitedError):
        await client.search("Berserk")
    assert len(rec.requests) == 3


async def test_server_error_exhausted(make_client):
    client, _ = make_client(lambda r: httpx.Response(503), max_retries=1)
    with pytest.raises(UpstreamError):
        await client.search("Berserk")


async def test_client_error_not_retried(make_client):
    client, rec = make_client(lambda r: httpx.Response(404))
    with pytest.raises(UpstreamError):
        await client.search("Berserk")
    assert len(rec.requests) == 1


async def test_timeout(make_client):
    def handler(req):
        raise httpx.ReadTimeout("slow", request=req)

    client, rec = make_client(handler, max_retries=1)
    with pytest.raises(UpstreamTimeoutError):
        await client.search("Berserk")
    assert len(rec.requests) == 2


async def test_connection_error(make_client):
    def handler(req):
        raise httpx.ConnectError("down", request=req)

    client, _ = make_client(handler, max_retries=0)
    with pytest.raises(UpstreamError):
        await client.search("Berserk")


async def test_redirect_is_not_followed(make_client):
    client, _ = make_client(lambda r: httpx.Response(302, headers={"Location": "https://evil.example/"}))
    with pytest.raises(UpstreamError):
        await client.search("Berserk")


async def test_api_level_error(make_client):
    client, _ = make_client(
        lambda r: httpx.Response(200, json={"error": {"code": "badvalue", "info": "nope"}})
    )
    with pytest.raises(UpstreamError, match="badvalue"):
        await client.search("Berserk")


async def test_retryable_api_error_maxlag(make_client):
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(200, json={"error": {"code": "maxlag", "info": "lagged"}})
        return httpx.Response(200, json={"query": {"pages": [page_berserk()]}})

    client, _ = make_client(handler)
    assert (await client.get_article(title="Berserk (manga)")).pageid == 1188452


async def test_response_size_limit(make_client):
    client, _ = make_client(
        lambda r: httpx.Response(200, content=b"{" + b" " * 5000 + b"}"), max_response_bytes=1000
    )
    with pytest.raises(UpstreamError, match="size limit"):
        await client.search("Berserk")


async def test_cache_avoids_second_request(make_client):
    client, rec = make_client()
    await client.search("Berserk")
    second = await client.search("Berserk")
    assert len(rec.requests) == 1 and second.source.cached is True


async def test_related_pages(make_client):
    client, rec = make_client()
    rel = await client.get_related_pages(title="Berserk (manga)", limit=5)
    assert rel.pageid == 1188452
    assert rel.pages[0].title == "Kentaro Miura" and rel.pages[0].relationship == "outgoing_link"
    assert rel.pages[1].extract is None
    assert rec.requests[1].url.params["gpllimit"] == "5"


async def test_related_pages_missing(make_client):
    client, _ = make_client()
    with pytest.raises(PageNotFoundError):
        await client.get_related_pages(title="Missing")


async def test_page_metadata(make_client):
    client, _ = make_client()
    meta = await client.get_page_metadata(pageid=1188452)
    assert meta.categories == ["Dark fantasy anime and manga"]
    assert meta.language_links[0].language == "ja"
    assert meta.length == 98765 and meta.last_touched == "2026-10-01T10:00:00Z"


def test_split_sections_without_headings():
    secs = split_sections("Just a lead paragraph.")
    assert len(secs) == 1 and secs[0].title == "Introduction"
