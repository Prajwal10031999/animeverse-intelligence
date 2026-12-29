"""MangaDex adapter (https://api.mangadex.org/docs). Metadata only: no chapter content, no cover hot-linking."""

from __future__ import annotations

import re
from typing import Any

from ..db import utc_now
from ..http import SourceError
from ..models.domain import (
    CrossIds,
    FuzzyDate,
    MediaType,
    PersonCredit,
    RelationEdge,
    SourceRecord,
    Tag,
    Titles,
    make_ref,
)
from ..resolution.classify import mangadex_content_type, mangadex_status
from .base import Capabilities, SourceAdapter, SourceInfo, as_int, clean_text

BASE = "https://api.mangadex.org"
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_RATINGS = ["safe", "suggestive"]
_REL = {
    "prequel": "PREQUEL",
    "sequel": "SEQUEL",
    "side_story": "SIDE_STORY",
    "spin_off": "SPIN_OFF",
    "adapted_from": "SOURCE",
    "alternate_version": "ALTERNATIVE",
    "main_story": "PARENT",
    "colored": "ALTERNATIVE",
    "preserialization": "PREQUEL",
    "serialization": "SEQUEL",
    "shared_universe": "OTHER",
    "based_on": "SOURCE",
}


def _first(d: Any, *langs: str) -> str | None:
    if not isinstance(d, dict):
        return None
    for lang in langs:
        if isinstance(d.get(lang), str) and d[lang].strip():
            return d[lang]
    return next((v for v in d.values() if isinstance(v, str) and v.strip()), None)


class MangaDexAdapter(SourceAdapter):
    info = SourceInfo(
        id="mangadex",
        name="MangaDex",
        kind="rest",
        base_url=BASE,
        auth="none for reads",
        capabilities=Capabilities(media_types=("manga",), cross_ids=True),
        rate_limit="~5 requests/s per IP (documented); client limited to 4/s",
        attribution="Metadata from MangaDex (mangadex.org).",
        policy_url="https://api.mangadex.org/docs/",
        notes=[
            "Metadata only. Chapters are never fetched or stored.",
            "Cover images are not displayed: MangaDex forbids hot-linking.",
        ],
    )

    def parse_manga(self, d: dict, detail: str, retrieved_at: str) -> SourceRecord:
        if not isinstance(d, dict) or not _UUID.match(str(d.get("id", ""))):
            raise SourceError("mangadex", "bad_response", "record without valid id")
        a = d.get("attributes") or {}
        lang = (a.get("originalLanguage") or "").lower() or None
        native_key = {"ja": "ja", "ko": "ko", "zh": "zh", "zh-hk": "zh-hk"}.get(lang or "", "")
        alt: list[dict] = [x for x in (a.get("altTitles") or []) if isinstance(x, dict)]
        native = next((x.get(native_key) for x in alt if native_key and x.get(native_key)), None)
        english_alt = next((x.get("en") for x in alt if x.get("en")), None)
        main = _first(a.get("title"), "en", "ja-ro", "ko-ro", "zh-ro")
        romaji = next((x.get(f"{native_key}-ro") for x in alt if native_key and x.get(f"{native_key}-ro")), None)
        synonyms = []
        for x in alt:
            for v in x.values():
                if isinstance(v, str) and v not in synonyms and v not in (main, native):
                    synonyms.append(v)
        staff, relations = [], []
        for r in d.get("relationships") or []:
            if not isinstance(r, dict):
                continue
            if r.get("type") in ("author", "artist"):
                name = (r.get("attributes") or {}).get("name")
                if name:
                    staff.append(
                        PersonCredit(
                            name=name,
                            role="Story" if r["type"] == "author" else "Art",
                            url=f"https://mangadex.org/author/{r.get('id')}",
                            provider="mangadex",
                        )
                    )
            elif r.get("type") == "manga" and _UUID.match(str(r.get("id", ""))):
                relations.append(
                    RelationEdge(
                        relation=_REL.get(str(r.get("related", "")), "OTHER"),
                        target_ref=make_ref("mangadex", "manga", r["id"]),
                        target_title=_first((r.get("attributes") or {}).get("title"), "en") or "(title not loaded)",
                        target_media_type="manga",
                        url=f"https://mangadex.org/title/{r['id']}",
                        provider="mangadex",
                    )
                )
        links = a.get("links") or {}
        tags = [
            Tag(name=_first((t.get("attributes") or {}).get("name"), "en") or "?")
            for t in (a.get("tags") or [])
            if isinstance(t, dict)
        ]
        genres = [
            _first((t.get("attributes") or {}).get("name"), "en") or "?"
            for t in (a.get("tags") or [])
            if isinstance(t, dict) and (t.get("attributes") or {}).get("group") == "genre"
        ]
        kt = str(links.get("kt", "")).strip()
        return SourceRecord(
            provider="mangadex",
            provider_id=d["id"],
            media_type=MediaType.manga,
            ref=make_ref("mangadex", "manga", d["id"]),
            url=f"https://mangadex.org/title/{d['id']}",
            titles=Titles(
                preferred=_first(a.get("title"), "en") or english_alt or main or "Untitled",
                romaji=romaji,
                english=_first(a.get("title"), "en") or english_alt,
                native=native,
                synonyms=synonyms[:15],
            ),
            content_type=mangadex_content_type(lang),
            format_raw=None,
            country={"ja": "JP", "ko": "KR", "zh": "CN", "zh-hk": "HK"}.get(lang or ""),
            original_language=lang,
            status=mangadex_status(a.get("status")),
            status_raw=a.get("status"),
            start_date=FuzzyDate(year=as_int(a.get("year"))),
            chapters=as_int(a.get("lastChapter")) if a.get("status") == "completed" else None,
            volumes=as_int(a.get("lastVolume")) if a.get("status") == "completed" else None,
            synopsis=clean_text(_first(a.get("description"), "en")),
            genres=genres,
            tags=tags,
            demographic=a.get("publicationDemographic"),
            staff=staff,
            relations=relations,
            is_adult=a.get("contentRating") in ("erotica", "pornographic"),
            cross_ids=CrossIds(
                mangadex=d["id"],
                anilist=str(links["al"]) if str(links.get("al", "")).isdigit() else None,
                mal=str(links["mal"]) if str(links.get("mal", "")).isdigit() else None,
                kitsu=kt if kt.isdigit() else None,
            ),
            external_links=[{"site": "Official English release", "url": links["engtl"]}]
            if str(links.get("engtl", "")).startswith("https://")
            else [],
            retrieved_at=retrieved_at,
            detail_level=detail,
        )

    async def search(self, query: str, media_type: str | None, limit: int) -> list[SourceRecord]:
        if media_type == "anime":
            return []
        res = await self.http.request_json(
            "mangadex",
            "GET",
            f"{BASE}/manga",
            params={
                "title": query,
                "limit": str(max(1, min(limit, 25))),
                "includes[]": ["author", "artist"],
                "contentRating[]": _RATINGS,
                "order[relevance]": "desc",
            },
        )
        body = res.data if isinstance(res.data, dict) else {}
        if body.get("result") not in (None, "ok"):
            raise SourceError("mangadex", "bad_response", "MangaDex returned an error result")
        now = utc_now()
        out = []
        for d in body.get("data") or []:
            try:
                out.append(self.parse_manga(d, "search", now))
            except SourceError:
                continue
        return out

    async def get_entity(self, kind: str, provider_id: str) -> SourceRecord:
        if kind != "manga" or not _UUID.match(provider_id):
            raise SourceError("mangadex", "not_found", "invalid MangaDex id", 404)
        res = await self.http.request_json(
            "mangadex", "GET", f"{BASE}/manga/{provider_id}", params={"includes[]": ["author", "artist"]}
        )
        body = res.data if isinstance(res.data, dict) else {}
        if not isinstance(body.get("data"), dict):
            raise SourceError("mangadex", "not_found", "record not found", 404)
        rec = self.parse_manga(body["data"], "full", utc_now())
        rec.raw = body["data"]
        return rec

    async def find_linked(self, titles: list[str], anilist_id: str | None, mal_id: str | None) -> SourceRecord | None:
        """Search by title, then accept ONLY an item whose own links point at the same AniList/MAL id."""
        if not titles or not (anilist_id or mal_id):
            return None
        for title in titles[:2]:
            for rec in await self.search(title, "manga", 10):
                if (anilist_id and rec.cross_ids.anilist == anilist_id) or (mal_id and rec.cross_ids.mal == mal_id):
                    return rec
        return None

    async def health_check(self) -> None:
        res = await self.http.request_json("mangadex", "GET", f"{BASE}/manga", params={"limit": "1"}, use_cache=False)
        if not isinstance(res.data, dict) or res.data.get("result") != "ok":
            raise SourceError("mangadex", "bad_response", "unexpected health response")
