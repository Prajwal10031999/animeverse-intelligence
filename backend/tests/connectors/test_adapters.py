"""Adapter tests: request construction and parsing against SYNTHETIC documented-shape responses."""

from __future__ import annotations

import json

import httpx
import pytest
from fixtures.synthetic_providers import ANILIST, _jikan_item
from fixtures.synthetic_providers import handler as synthetic

from animeverse.http import SafeHttpClient, SourceError
from animeverse.models.domain import ContentType, ReleaseStatus
from animeverse.sources.anilist import AniListAdapter
from animeverse.sources.jikan import JikanAdapter
from animeverse.sources.kitsu import KitsuAdapter
from animeverse.sources.mangadex import MangaDexAdapter

pytestmark = pytest.mark.anyio


async def _no_sleep(_s):
    return None


class Rec:
    def __init__(self, handler):
        self.handler, self.requests = handler, []

    def __call__(self, r):
        self.requests.append(r)
        return self.handler(r)


def http(handler):
    rec = Rec(handler)
    return SafeHttpClient(None, "test/1", transport=httpx.MockTransport(rec), sleep=_no_sleep), rec


# ---------------------------------------------------------------- AniList
async def test_anilist_search_request_and_parse():
    client, rec = http(synthetic)
    out = await AniListAdapter(client).search("Berserk", "manga", 5)
    body = json.loads(rec.requests[0].content)
    assert rec.requests[0].method == "POST" and str(rec.requests[0].url) == "https://graphql.anilist.co"
    assert body["variables"] == {"q": "Berserk", "n": 5, "type": "MANGA"} and "SEARCH_MATCH" in body["query"]
    assert [r.ref for r in out] == ["anilist:manga:30002"]
    r = out[0]
    assert r.content_type == ContentType.manga and r.status == ReleaseStatus.releasing
    assert r.cross_ids.mal == "2" and r.start_date.iso() == "1989-08-25"
    assert r.synopsis.startswith("[synthetic fixture]") and "<br>" not in r.synopsis


async def test_anilist_full_record():
    client, _ = http(synthetic)
    r = await AniListAdapter(client).get_entity("anime", "33")
    assert r.detail_level == "full" and r.episodes == 25 and r.organizations[0].name == "OLM"
    assert r.relations[0].relation == "SOURCE" and r.relations[0].target_ref == "anilist:manga:30002"
    assert {s.role for s in r.staff} == {"Original Creator", "Director"}
    assert any(t.is_spoiler for t in r.tags) and r.raw["id"] == 33


async def test_anilist_404_and_rate_limit_and_partial():
    client, _ = http(lambda r: httpx.Response(404, json={"data": {"Media": None}, "errors": [
        {"message": "Not Found.", "status": 404}]}))
    with pytest.raises(SourceError) as e:
        await AniListAdapter(client).get_entity("anime", "1")
    assert e.value.kind == "not_found"
    client, _ = http(lambda r: httpx.Response(429, headers={"Retry-After": "60"}))
    with pytest.raises(SourceError) as e:
        await AniListAdapter(client).search("x", None, 5)
    assert e.value.kind == "rate_limited"
    partial = {"data": {"Page": {"media": [ANILIST[0]]}}, "errors": [{"message": "field x failed", "status": 500}]}
    client, _ = http(lambda r: httpx.Response(200, json=partial))
    assert len(await AniListAdapter(client).search("Berserk", None, 5)) == 1


async def test_anilist_schema_error_falls_back_to_minimal_query():
    calls = []

    def h(r):
        body = json.loads(r.content)
        calls.append(body["query"])
        if "relations" in body["query"]:
            return httpx.Response(400, json={"data": None, "errors": [{"message": "Unknown argument", "status": 400}]})
        return httpx.Response(200, json={"data": {"Media": ANILIST[1]}})

    client, _ = http(h)
    r = await AniListAdapter(client).get_entity("anime", "33")
    assert r.detail_level == "partial" and len(calls) == 2


async def test_anilist_missing_optional_fields():
    m = {"id": 5, "type": "MANGA", "format": None, "title": {"romaji": "X"}}
    r = AniListAdapter(None).parse_media(m, "search", "t")  # type: ignore[arg-type]
    assert r.titles.preferred == "X" and r.content_type == ContentType.unknown and r.cover_url is None
    with pytest.raises(SourceError):
        AniListAdapter(None).parse_media({"title": {}}, "search", "t")  # type: ignore[arg-type]


async def test_anilist_bad_shape():
    client, _ = http(lambda r: httpx.Response(200, json=["not", "a", "dict"]))
    with pytest.raises(SourceError) as e:
        await AniListAdapter(client).search("x", None, 5)
    assert e.value.kind == "bad_response"


# ---------------------------------------------------------------- Jikan
async def test_jikan_search_both_kinds_and_parse():
    client, rec = http(synthetic)
    out = await JikanAdapter(client).search("Berserk", None, 5)
    paths = [r.url.path for r in rec.requests]
    assert paths == ["/v4/anime", "/v4/manga"]
    assert rec.requests[0].url.params["sfw"] == "true" and rec.requests[0].url.params["limit"] == "5"
    manga = next(r for r in out if r.media_type.value == "manga")
    assert manga.ref == "jikan:manga:2" and manga.status == ReleaseStatus.releasing
    assert manga.staff[0].name == "Miura, Kentarou" and manga.scores[0].scale == 10


async def test_jikan_full_with_partial_subresource_failure():
    def h(r):
        if r.url.path.endswith("/characters"):
            return httpx.Response(500)
        return synthetic(r)

    client, _ = http(h)
    rec = await JikanAdapter(client).get_entity("anime", "33")
    assert rec.episodes == 26 and rec.detail_level == "partial"


async def test_jikan_rejects_bad_ids_without_request():
    client, rec = http(synthetic)
    with pytest.raises(SourceError):
        await JikanAdapter(client).get_entity("anime", "../x")
    assert rec.requests == []


def test_jikan_manhwa_type_sets_country():
    item = _jikan_item(next(m for m in ANILIST if m["id"] == 105398))
    r = JikanAdapter(None).parse_media(item, "manga", "search", "t")  # type: ignore[arg-type]
    assert r.content_type == ContentType.manhwa and r.country == "KR"


# ---------------------------------------------------------------- Kitsu
KITSU = {"data": [{"id": "7442", "type": "anime", "attributes": {
    "canonicalTitle": "Attack on Titan", "titles": {"en": "Attack on Titan", "en_jp": "Shingeki no Kyojin",
                                                    "ja_jp": "進撃の巨人"},
    "abbreviatedTitles": ["AoT"], "synopsis": "Synthetic.", "startDate": "2013-04-07", "endDate": "2013-09-28",
    "status": "finished", "subtype": "TV", "episodeCount": 25, "averageRating": "84.2", "userCount": 10,
    "posterImage": {"large": "https://media.kitsu.app/anime/poster_images/7442/large.jpg"}, "nsfw": False,
    "slug": "attack-on-titan"},
    "relationships": {"mappings": {"data": [{"type": "mappings", "id": "m1"}, {"type": "mappings", "id": "m2"}]}}}],
    "included": [{"id": "m1", "type": "mappings", "attributes": {"externalSite": "myanimelist/anime",
                                                                  "externalId": "16498"}},
                 {"id": "m2", "type": "mappings", "attributes": {"externalSite": "anilist/anime",
                                                                  "externalId": "16498"}}]}


async def test_kitsu_search_parses_mappings():
    client, rec = http(lambda r: httpx.Response(200, json=KITSU))
    out = await KitsuAdapter(client).search("attack on titan", "anime", 50)
    p = rec.requests[0].url.params
    assert p["filter[text]"] == "attack on titan" and p["page[limit]"] == "20" and p["include"] == "mappings"
    r = out[0]
    assert r.cross_ids.mal == "16498" and r.cross_ids.anilist == "16498" and r.titles.native == "進撃の巨人"
    assert r.start_date.iso() == "2013-04-07" and r.scores[0].value == 84.2 and r.cover_url
    assert r.url == "https://kitsu.app/anime/attack-on-titan"


async def test_kitsu_outage():
    client, _ = http(synthetic)  # synthetic Kitsu always returns 503
    with pytest.raises(SourceError) as e:
        await KitsuAdapter(client).search("x", "anime", 5)
    assert e.value.kind == "unavailable"


async def test_kitsu_bad_rating_ignored():
    bad = json.loads(json.dumps(KITSU))
    bad["data"][0]["attributes"]["averageRating"] = "n/a"
    client, _ = http(lambda r: httpx.Response(200, json=bad))
    assert (await KitsuAdapter(client).search("x", "anime", 5))[0].scores == []


# ---------------------------------------------------------------- MangaDex
async def test_mangadex_search_params_and_parse():
    client, rec = http(synthetic)
    out = await MangaDexAdapter(client).search("Solo Leveling", None, 10)
    params = rec.requests[0].url.params
    assert params.get_list("contentRating[]") == ["safe", "suggestive"]
    assert params.get_list("includes[]") == ["author", "artist"]
    r = out[0]
    assert r.content_type == ContentType.manhwa and r.country == "KR" and r.cross_ids.anilist == "105398"
    assert r.cover_url is None  # never hot-link MangaDex covers
    assert r.titles.native == "나 혼자만 레벨업" and r.titles.romaji == "Na Honjaman Level Up"
    assert {s.role for s in r.staff} == {"Story", "Art"}


async def test_mangadex_anime_search_is_skipped_and_ids_validated():
    client, rec = http(synthetic)
    assert await MangaDexAdapter(client).search("x", "anime", 5) == []
    with pytest.raises(SourceError):
        await MangaDexAdapter(client).get_entity("manga", "not-a-uuid")
    assert rec.requests == []


async def test_mangadex_find_linked_requires_matching_ids():
    client, _ = http(synthetic)
    md = MangaDexAdapter(client)
    assert (await md.find_linked(["Solo Leveling"], "105398", None)).provider_id.startswith("32d76d19")
    assert await md.find_linked(["Solo Leveling"], "999", "888") is None


async def test_mangadex_error_result():
    client, _ = http(lambda r: httpx.Response(200, json={"result": "error", "errors": []}))
    with pytest.raises(SourceError):
        await MangaDexAdapter(client).search("x", None, 5)
