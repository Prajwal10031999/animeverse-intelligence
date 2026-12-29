"""SYNTHETIC provider responses for offline tests and the fixture-mode E2E server.

These are hand-written to match the documented response SHAPES of AniList (GraphQL), Jikan v4, Kitsu (JSON:API)
and MangaDex. They are NOT recordings of real API responses. Synopses are deliberately marked "[synthetic
fixture]" so they can never be mistaken for real research output. Field values (ids, dates, staff) are
plausible but must not be treated as verified facts.

Kitsu deliberately answers 503 to exercise partial-outage handling.
"""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

FIXTURE_LABEL = "synthetic"


def _media(id_, mal, type_, fmt, romaji, english, native, *, country="JP", status="FINISHED", start=(2000, 1, 1),
           end=None, episodes=None, chapters=None, volumes=None, staff=(), studios=(), relations=(), synonyms=(),
           genres=("Action",), characters=(), score=80, cover=True, source="ORIGINAL"):
    return {
        "id": id_, "idMal": mal, "type": type_, "format": fmt, "status": status, "countryOfOrigin": country,
        "isAdult": False, "source": source,
        "title": {"romaji": romaji, "english": english, "native": native, "userPreferred": romaji},
        "synonyms": list(synonyms),
        "startDate": {"year": start[0], "month": start[1], "day": start[2]} if start else {"year": None},
        "endDate": ({"year": end[0], "month": end[1], "day": end[2]} if end else {"year": None, "month": None,
                                                                                    "day": None}),
        "season": None, "seasonYear": None, "episodes": episodes, "duration": 24 if episodes else None,
        "chapters": chapters, "volumes": volumes,
        "coverImage": {"large": f"https://s4.anilist.co/file/anilistcdn/media/cover/{id_}.jpg",
                       "extraLarge": f"https://s4.anilist.co/file/anilistcdn/media/cover/{id_}.jpg"} if cover else {},
        "bannerImage": None, "genres": list(genres), "siteUrl": f"https://anilist.co/{type_.lower()}/{id_}",
        "description": f"[synthetic fixture] {english or romaji}: a story about a protagonist in a dangerous "
                       f"world.<br><br>(Source: fixture)",
        "tags": [{"name": "Tragedy", "rank": 80, "isMediaSpoiler": False, "isGeneralSpoiler": False},
                 {"name": "Twist reveal", "rank": 60, "isMediaSpoiler": True, "isGeneralSpoiler": False}],
        "averageScore": score, "meanScore": score, "popularity": 1000, "favourites": 100,
        "nextAiringEpisode": None, "externalLinks": [],
        "studios": {"edges": [{"isMain": True, "node": {"id": sid, "name": sname, "isAnimationStudio": True,
                                                        "siteUrl": f"https://anilist.co/studio/{sid}"}}
                              for sid, sname in studios]},
        "staff": {"edges": [{"role": role, "node": {"id": pid, "name": {"full": pname, "native": None},
                                                    "siteUrl": f"https://anilist.co/staff/{pid}"}}
                            for pid, pname, role in staff]},
        "relations": {"edges": [{"relationType": rel, "node": {
            "id": rid, "type": rtype, "format": rfmt, "status": "FINISHED",
            "title": {"userPreferred": rtitle, "romaji": rtitle, "english": rtitle, "native": None},
            "startDate": {"year": ryear}, "siteUrl": f"https://anilist.co/{rtype.lower()}/{rid}",
            "coverImage": {"large": f"https://s4.anilist.co/file/anilistcdn/media/cover/{rid}.jpg"}}}
            for rel, rid, rtype, rfmt, rtitle, ryear in relations]},
        "characters": {"edges": [{"role": "MAIN", "node": {"id": cid, "name": {"full": cname, "native": None},
                                                           "image": {"large": None},
                                                           "siteUrl": f"https://anilist.co/character/{cid}"},
                                  "voiceActors": []} for cid, cname in characters]},
    }


ANILIST: list[dict[str, Any]] = [
    _media(30002, 2, "MANGA", "MANGA", "Berserk", "Berserk", "ベルセルク", status="RELEASING", start=(1989, 8, 25),
           staff=[(96879, "Kentaro Miura", "Story & Art")], characters=[(422, "Guts")], volumes=None,
           relations=[("ADAPTATION", 33, "ANIME", "TV", "Berserk", 1997),
                      ("ADAPTATION", 21560, "ANIME", "TV", "Berserk", 2016)], source="ORIGINAL"),
    _media(33, 33, "ANIME", "TV", "Kenpuu Denki Berserk", "Berserk", "剣風伝奇ベルセルク", start=(1997, 10, 8),
           end=(1998, 4, 1), episodes=25, studios=[(73, "OLM")], source="MANGA",
           staff=[(96879, "Kentaro Miura", "Original Creator"), (100001, "Naohito Takahashi", "Director")],
           relations=[("SOURCE", 30002, "MANGA", "MANGA", "Berserk", 1989)]),
    _media(21560, 32379, "ANIME", "TV", "Berserk (2016)", "Berserk", "ベルセルク", start=(2016, 7, 1),
           end=(2016, 9, 16), episodes=12, studios=[(6145, "GEMBA"), (6146, "Millepensee")], source="MANGA",
           staff=[(96879, "Kentaro Miura", "Original Creator")],
           relations=[("SOURCE", 30002, "MANGA", "MANGA", "Berserk", 1989),
                      ("SEQUEL", 97643, "ANIME", "TV", "Berserk 2nd Season", 2017)]),
    _media(118586, 126287, "MANGA", "MANGA", "Sousou no Frieren", "Frieren: Beyond Journey's End",
           "葬送のフリーレン", status="RELEASING", start=(2020, 4, 28),
           staff=[(200001, "Kanehito Yamada", "Story"), (200002, "Tsukasa Abe", "Art")],
           relations=[("ADAPTATION", 154587, "ANIME", "TV", "Frieren: Beyond Journey's End", 2023)]),
    _media(154587, 52991, "ANIME", "TV", "Sousou no Frieren", "Frieren: Beyond Journey's End", "葬送のフリーレン",
           start=(2023, 9, 29), end=(2024, 3, 22), episodes=28, studios=[(11, "Madhouse")], source="MANGA",
           staff=[(200001, "Kanehito Yamada", "Original Story"), (200002, "Tsukasa Abe", "Original Character "
                                                                                       "Design")],
           relations=[("SOURCE", 118586, "MANGA", "MANGA", "Frieren: Beyond Journey's End", 2020)]),
    _media(105398, 121496, "MANGA", "MANGA", "Na Honjaman Level Up", "Solo Leveling", "나 혼자만 레벨업",
           country="KR", start=(2018, 3, 4), end=(2021, 12, 29), chapters=201, volumes=None,
           staff=[(300001, "Chugong", "Original Story"), (300002, "DUBU", "Art")],
           relations=[("ADAPTATION", 151807, "ANIME", "TV", "Solo Leveling", 2024),
                      ("SOURCE", 105399, "MANGA", "NOVEL", "Solo Leveling (novel)", 2016)]),
    _media(151807, 52299, "ANIME", "TV", "Ore dake Level Up na Ken", "Solo Leveling", "俺だけレベルアップな件",
           start=(2024, 1, 7), end=(2024, 3, 31), episodes=12, studios=[(56, "A-1 Pictures")], source="MANGA",
           relations=[("SOURCE", 105398, "MANGA", "MANGA", "Solo Leveling", 2018)]),
]
ANILIST_STAFF = {96879: {"id": 96879, "name": {"full": "Kentaro Miura", "native": "三浦建太郎", "alternative": []},
                         "description": "[synthetic fixture] Manga artist.", "primaryOccupations": ["Mangaka"],
                         "dateOfBirth": {"year": 1966, "month": 7, "day": 11}, "homeTown": None,
                         "siteUrl": "https://anilist.co/staff/96879", "image": {"large": None},
                         "staffMedia": {"edges": [{"staffRole": "Story & Art", "node": {
                             "id": 30002, "type": "MANGA", "format": "MANGA", "title": {"userPreferred": "Berserk"},
                             "startDate": {"year": 1989}, "siteUrl": "https://anilist.co/manga/30002",
                             "coverImage": {"large": None}}}]}, "characters": {"edges": []}}}
ANILIST_STUDIO = {73: {"id": 73, "name": "OLM", "isAnimationStudio": True, "siteUrl": "https://anilist.co/studio/73",
                       "media": {"edges": [{"isMainStudio": True, "node": {
                           "id": 33, "type": "ANIME", "format": "TV", "title": {"userPreferred": "Berserk"},
                           "startDate": {"year": 1997}, "siteUrl": "https://anilist.co/anime/33",
                           "coverImage": {"large": None}}}]}}}


def _jikan_item(m: dict[str, Any]) -> dict[str, Any]:
    kind = m["type"].lower()
    jtype = {"TV": "TV", "MANGA": "Manhwa" if m["countryOfOrigin"] == "KR" else "Manga"}.get(m["format"], "TV")
    status = ({"FINISHED": "Finished Airing", "RELEASING": "Currently Airing"} if kind == "anime"
              else {"FINISHED": "Finished", "RELEASING": "Publishing"})[m["status"]]
    sd = m["startDate"]
    dates = {"from": None, "to": None, "prop": {"from": {"day": sd.get("day"), "month": sd.get("month"),
                                                         "year": sd.get("year")},
                                                "to": {"day": None, "month": None, "year": None}}}
    item = {
        "mal_id": m["idMal"], "url": f"https://myanimelist.net/{kind}/{m['idMal']}",
        "images": {"jpg": {"image_url": f"https://cdn.myanimelist.net/images/{kind}/{m['idMal']}.jpg",
                           "large_image_url": f"https://cdn.myanimelist.net/images/{kind}/{m['idMal']}l.jpg"}},
        "title": m["title"]["romaji"], "title_english": m["title"]["english"], "title_japanese": m["title"]["native"],
        "title_synonyms": [], "titles": [{"type": "Default", "title": m["title"]["romaji"]}],
        "type": jtype, "status": status, "synopsis": "[synthetic fixture] Jikan synopsis text.",
        "background": None, "score": 8.5, "scored_by": 1000,
        "genres": [{"name": g} for g in m["genres"]], "themes": [], "demographics": [{"name": "Seinen"}],
        "relations": [],
    }
    if kind == "anime":
        item.update({"aired": dates, "episodes": m["episodes"], "season": None, "year": sd.get("year"),
                     "studios": [{"mal_id": s["node"]["id"], "type": "anime", "name": s["node"]["name"],
                                  "url": "https://myanimelist.net/anime/producer/1"} for s in m["studios"]["edges"]],
                     "producers": [], "licensors": [], "source": "Manga"})
        # deliberate conflict for reconciliation tests: Jikan reports one more episode for the 1997 series
        if m["idMal"] == 33:
            item["episodes"] = 26
    else:
        item.update({"published": dates, "chapters": m["chapters"], "volumes": m["volumes"],
                     "authors": [{"mal_id": 1868, "type": "people", "name": "Miura, Kentarou",
                                  "url": "https://myanimelist.net/people/1868"}] if m["id"] == 30002 else [],
                     "serializations": []})
    return item


def _anilist_response(body: dict[str, Any]) -> dict[str, Any]:
    q, v = body.get("query", ""), body.get("variables") or {}
    if "TRENDING_DESC" in q:
        return {"data": {"Page": {"media": [m for m in ANILIST if m["type"] == v.get("type")]}}}
    if "staff(search" in q:
        return {"data": {"Page": {"staff": [s for s in ANILIST_STAFF.values()
                                            if v.get("q", "").lower() in s["name"]["full"].lower()]}}}
    if "studios(search" in q:
        return {"data": {"Page": {"studios": [s for s in ANILIST_STUDIO.values()
                                              if v.get("q", "").lower() in s["name"].lower()]}}}
    if "characters(search" in q:
        return {"data": {"Page": {"characters": []}}}
    if "Staff(id" in q:
        s = ANILIST_STAFF.get(v.get("id"))
        return {"data": {"Staff": s}} if s else {"data": {"Staff": None}, "errors": [{"message": "Not Found.",
                                                                                      "status": 404}]}
    if "Studio(id" in q:
        s = ANILIST_STUDIO.get(v.get("id"))
        return {"data": {"Studio": s}} if s else {"data": {"Studio": None}, "errors": [{"message": "Not Found.",
                                                                                        "status": 404}]}
    if "media(search" in q:
        needle = str(v.get("q", "")).lower()
        hits = [m for m in ANILIST if (not v.get("type") or m["type"] == v["type"]) and any(
            needle in (t or "").lower() for t in m["title"].values())]
        return {"data": {"Page": {"media": hits}}}
    if "Media(idMal" in q:
        hit = next((m for m in ANILIST if m["idMal"] == v.get("mal") and m["type"] == v.get("type")), None)
        return {"data": {"Media": hit}} if hit else {"data": {"Media": None}, "errors": [{"message": "Not Found.",
                                                                                          "status": 404}]}
    if "Media(id" in q:
        hit = next((m for m in ANILIST if m["id"] == v.get("id")), None)
        return {"data": {"Media": hit}} if hit else {"data": {"Media": None}, "errors": [{"message": "Not Found.",
                                                                                          "status": 404}]}
    return {"data": None, "errors": [{"message": "fixture: unsupported query", "status": 400}]}


def _jikan_response(path: str, params: dict[str, str]) -> httpx.Response:
    m = re.match(r"^/v4/(anime|manga)$", path)
    if m:
        kind, needle = m.group(1), params.get("q", "").lower()
        data = [_jikan_item(x) for x in ANILIST if x["type"].lower() == kind and any(
            needle in (t or "").lower() for t in x["title"].values())]
        return httpx.Response(200, json={"pagination": {"has_next_page": False}, "data": data})
    m = re.match(r"^/v4/(anime|manga)/(\d+)(/full|/characters|/staff)?$", path)
    if m:
        kind, mal, sub = m.group(1), int(m.group(2)), m.group(3)
        x = next((a for a in ANILIST if a["type"].lower() == kind and a["idMal"] == mal), None)
        if x is None:
            return httpx.Response(404, json={"status": 404, "type": "BadResponseException", "message": "Not Found"})
        if sub == "/characters":
            return httpx.Response(200, json={"data": []})
        if sub == "/staff":
            return httpx.Response(200, json={"data": []})
        return httpx.Response(200, json={"data": _jikan_item(x)})
    if path.startswith("/v4/people") or path.startswith("/v4/producers") or path.startswith("/v4/characters"):
        return httpx.Response(200, json={"data": []})
    return httpx.Response(404, json={"status": 404})


def _mangadex_response(path: str, params: dict[str, Any]) -> httpx.Response:
    if path == "/manga" and "solo" in str(params.get("title", "")).lower():
        return httpx.Response(200, json={"result": "ok", "response": "collection", "limit": 10, "offset": 0,
                                         "total": 1, "data": [{
            "id": "32d76d19-8a05-4db0-9fc2-e0b0648fe9d0", "type": "manga",
            "attributes": {"title": {"en": "Solo Leveling"}, "altTitles": [{"ko": "나 혼자만 레벨업"},
                                                                           {"ko-ro": "Na Honjaman Level Up"}],
                           "description": {"en": "[synthetic fixture] MangaDex description."},
                           "links": {"al": "105398", "mal": "121496"}, "originalLanguage": "ko",
                           "status": "completed", "year": 2018, "contentRating": "safe",
                           "publicationDemographic": None, "lastChapter": "200", "lastVolume": "",
                           "tags": [{"id": "t1", "type": "tag", "attributes": {"name": {"en": "Long Strip"},
                                                                              "group": "format"}}]},
            "relationships": [{"id": "a1", "type": "author", "attributes": {"name": "Chugong"}},
                              {"id": "a2", "type": "artist", "attributes": {"name": "DUBU (REDICE STUDIO)"}}]}]})
    if path == "/manga":
        return httpx.Response(200, json={"result": "ok", "response": "collection", "data": [], "limit": 10,
                                         "offset": 0, "total": 0})
    return httpx.Response(404, json={"result": "error"})


def handler(request: httpx.Request) -> httpx.Response:
    host = request.url.host
    if host == "graphql.anilist.co":
        return httpx.Response(200, json=_anilist_response(json.loads(request.content or b"{}")))
    if host == "api.jikan.moe":
        return _jikan_response(request.url.path, dict(request.url.params))
    if host in ("kitsu.io", "kitsu.app"):
        return httpx.Response(503, json={"errors": [{"title": "fixture: simulated outage"}]})
    if host == "api.mangadex.org":
        params: dict[str, Any] = {}
        for k, v in request.url.params.multi_items():
            params.setdefault(k, v)
        return _mangadex_response(request.url.path, params)
    return httpx.Response(599, json={"error": f"fixture: unexpected host {host}"})


def transport() -> httpx.MockTransport:
    return httpx.MockTransport(handler)
