"""Jikan v4 adapter (https://docs.api.jikan.moe). Unofficial MyAnimeList API — not affiliated with MAL."""

from __future__ import annotations

from typing import Any

from ..db import utc_now
from ..http import SourceError
from ..models.domain import (
    CharacterRef,
    CrossIds,
    EntitySummaryRecord,
    FuzzyDate,
    MediaType,
    OrgCredit,
    PersonCredit,
    RelationEdge,
    Score,
    SourceRecord,
    Tag,
    Titles,
    make_ref,
)
from ..resolution.classify import jikan_content_type, jikan_status
from .base import Capabilities, SourceAdapter, SourceInfo, as_int, clean_text, safe_image

BASE = "https://api.jikan.moe/v4"
_RELATION_MAP = {
    "adaptation": "ADAPTATION",
    "source": "SOURCE",
    "sequel": "SEQUEL",
    "prequel": "PREQUEL",
    "side story": "SIDE_STORY",
    "spin-off": "SPIN_OFF",
    "alternative version": "ALTERNATIVE",
    "alternative setting": "ALTERNATIVE",
    "parent story": "PARENT",
    "summary": "SUMMARY",
    "character": "CHARACTER",
    "full story": "PARENT",
    "other": "OTHER",
}


def _prop_date(obj: Any) -> FuzzyDate:
    if not isinstance(obj, dict):
        return FuzzyDate()
    return FuzzyDate(year=as_int(obj.get("year")), month=as_int(obj.get("month")), day=as_int(obj.get("day")))


def _image(item: dict) -> str | None:
    jpg = (item.get("images") or {}).get("jpg") or {}
    return safe_image(jpg.get("large_image_url") or jpg.get("image_url"))


class JikanAdapter(SourceAdapter):
    info = SourceInfo(
        id="jikan",
        name="Jikan (unofficial MyAnimeList API)",
        kind="rest",
        base_url=BASE,
        auth="none",
        capabilities=Capabilities(people=True, studios=True, characters=True, relations=True),
        rate_limit="3 requests/s and 60 requests/min (documented); client limited to ~55/min",
        attribution="Data from MyAnimeList via the unofficial Jikan API. Jikan is not affiliated with MyAnimeList.net.",
        policy_url="https://jikan.moe",
        official=False,
        notes=["Independently operated scraper of MyAnimeList; responses cached 24 h upstream."],
    )

    async def _get(self, path: str, params: dict | None = None) -> Any:
        res = await self.http.request_json("jikan", "GET", f"{BASE}{path}", params=params)
        if not isinstance(res.data, dict):
            raise SourceError("jikan", "bad_response", "unexpected response shape")
        return res.data.get("data")

    def parse_media(self, d: dict[str, Any], kind: str, detail: str, retrieved_at: str) -> SourceRecord:
        if not isinstance(d, dict) or as_int(d.get("mal_id")) is None:
            raise SourceError("jikan", "bad_response", "record without mal_id")
        mal_id = str(d["mal_id"])
        titles = d.get("titles") or []
        by_type = {t.get("type"): t.get("title") for t in titles if isinstance(t, dict)}
        synonyms = [t.get("title") for t in titles if isinstance(t, dict) and t.get("type") == "Synonym"]
        synonyms += [s for s in (d.get("title_synonyms") or []) if isinstance(s, str) and s not in synonyms]
        english = d.get("title_english") or by_type.get("English")
        romaji = d.get("title") or by_type.get("Default")
        dates = d.get("aired") if kind == "anime" else d.get("published")
        prop = (dates or {}).get("prop") or {}
        orgs: list[OrgCredit] = []
        for role, key in (
            ("animation_studio", "studios"),
            ("producer", "producers"),
            ("licensor", "licensors"),
            ("serialization", "serializations"),
        ):
            for o in d.get(key) or []:
                if isinstance(o, dict) and o.get("name"):
                    ref = (
                        make_ref("jikan", "studio", o["mal_id"])
                        if key != "serializations" and o.get("mal_id")
                        else None
                    )
                    orgs.append(OrgCredit(ref=ref, name=o["name"], role=role, url=o.get("url"), provider="jikan"))
        staff = [
            PersonCredit(
                ref=make_ref("jikan", "person", a["mal_id"]) if a.get("mal_id") else None,
                name=a.get("name") or "?",
                role=a.get("type") or "Author",
                url=a.get("url"),
                provider="jikan",
            )
            for a in (d.get("authors") or [])
            if isinstance(a, dict)
        ]
        relations = []
        for group in d.get("relations") or []:
            if not isinstance(group, dict):
                continue
            rel = _RELATION_MAP.get(str(group.get("relation", "")).strip().lower(), "OTHER")
            for e in group.get("entry") or []:
                if isinstance(e, dict) and e.get("mal_id") and e.get("type") in ("anime", "manga"):
                    relations.append(
                        RelationEdge(
                            relation=rel,
                            target_ref=make_ref("jikan", e["type"], e["mal_id"]),
                            target_title=e.get("name") or "?",
                            target_media_type=e["type"],
                            target_mal_id=str(e["mal_id"]),
                            url=e.get("url"),
                            provider="jikan",
                        )
                    )
        scores = []
        if isinstance(d.get("score"), int | float):
            scores.append(
                Score(
                    label="MyAnimeList score (via Jikan)",
                    value=float(d["score"]),
                    scale=10,
                    votes=as_int(d.get("scored_by")),
                    provider="jikan",
                )
            )
        genres = [g.get("name") for g in (d.get("genres") or []) if isinstance(g, dict) and g.get("name")]
        tags = [Tag(name=g.get("name")) for g in (d.get("themes") or []) if isinstance(g, dict) and g.get("name")]
        demo = next((g.get("name") for g in (d.get("demographics") or []) if isinstance(g, dict)), None)
        ct = jikan_content_type(d.get("type"), kind)
        return SourceRecord(
            provider="jikan",
            provider_id=mal_id,
            media_type=MediaType(kind),
            ref=make_ref("jikan", kind, mal_id),
            url=d.get("url") or f"https://myanimelist.net/{kind}/{mal_id}",
            titles=Titles(
                preferred=english or romaji or "Untitled",
                romaji=romaji,
                english=english,
                native=d.get("title_japanese") or by_type.get("Japanese"),
                synonyms=synonyms,
            ),
            content_type=ct,
            format_raw=d.get("type"),
            country={"manhwa": "KR", "manhua": "CN"}.get(ct.value),
            status=jikan_status(d.get("status")),
            status_raw=d.get("status"),
            start_date=_prop_date(prop.get("from")),
            end_date=_prop_date(prop.get("to")),
            season=(f"{d.get('season')} {d.get('year')}".title() if d.get("season") and d.get("year") else None),
            episodes=as_int(d.get("episodes")),
            chapters=as_int(d.get("chapters")),
            volumes=as_int(d.get("volumes")),
            source_material=d.get("source"),
            synopsis=clean_text(d.get("synopsis")),
            background=clean_text(d.get("background")),
            genres=genres,
            tags=tags,
            demographic=demo,
            cover_url=_image(d),
            staff=staff,
            organizations=orgs,
            relations=relations,
            scores=scores,
            cross_ids=CrossIds(mal=mal_id),
            is_adult=any(g in ("Hentai", "Erotica") for g in genres),
            retrieved_at=retrieved_at,
            detail_level=detail,
        )

    async def search(self, query: str, media_type: str | None, limit: int) -> list[SourceRecord]:
        kinds = [media_type] if media_type in ("anime", "manga") else ["anime", "manga"]
        out: list[SourceRecord] = []
        now = utc_now()
        n = max(1, min(limit, 25))
        for kind in kinds:
            items = await self._get(f"/{kind}", {"q": query, "limit": str(n), "sfw": "true"})
            for d in items or []:
                try:
                    out.append(self.parse_media(d, kind, "search", now))
                except SourceError:
                    continue
        return out

    async def get_entity(self, kind: str, provider_id: str) -> SourceRecord:
        if kind not in ("anime", "manga") or not provider_id.isdigit():
            raise SourceError("jikan", "not_found", "invalid MyAnimeList id", 404)
        d = await self._get(f"/{kind}/{provider_id}/full")
        rec = self.parse_media(d, kind, "full", utc_now())
        rec.raw = d if isinstance(d, dict) else None
        # Characters and staff are separate endpoints; failures here only reduce detail.
        try:
            chars = await self._get(f"/{kind}/{provider_id}/characters") or []
            rec.characters = [self._character(c) for c in chars[:18] if isinstance(c, dict) and c.get("character")]
        except SourceError:
            rec.detail_level = "partial"
        if kind == "anime":
            try:
                staff = await self._get(f"/anime/{provider_id}/staff") or []
                for s in staff[:25]:
                    p = (s or {}).get("person") or {}
                    if p.get("mal_id"):
                        rec.staff.append(
                            PersonCredit(
                                ref=make_ref("jikan", "person", p["mal_id"]),
                                name=p.get("name") or "?",
                                role=", ".join(s.get("positions") or []) or "Staff",
                                url=p.get("url"),
                                provider="jikan",
                            )
                        )
            except SourceError:
                rec.detail_level = "partial"
        return rec

    @staticmethod
    def _character(c: dict) -> CharacterRef:
        ch = c["character"]
        vas = [
            PersonCredit(
                ref=make_ref("jikan", "person", (v.get("person") or {}).get("mal_id")),
                name=(v.get("person") or {}).get("name") or "?",
                role="Voice actor (Japanese)",
                url=(v.get("person") or {}).get("url"),
                provider="jikan",
            )
            for v in (c.get("voice_actors") or [])
            if isinstance(v, dict) and v.get("language") == "Japanese" and (v.get("person") or {}).get("mal_id")
        ]
        return CharacterRef(
            ref=make_ref("jikan", "character", ch.get("mal_id")),
            name=ch.get("name") or "?",
            role=c.get("role"),
            image=_image(ch),
            url=ch.get("url"),
            voice_actors=vas[:2],
            provider="jikan",
        )

    async def search_people(self, query: str, limit: int) -> list[EntitySummaryRecord]:
        items = await self._get("/people", {"q": query, "limit": str(max(1, min(limit, 25)))}) or []
        now = utc_now()
        return [
            EntitySummaryRecord(
                provider="jikan",
                provider_id=str(p["mal_id"]),
                kind="person",
                ref=make_ref("jikan", "person", p["mal_id"]),
                url=p.get("url") or "",
                name=p.get("name") or "?",
                image=_image(p),
                retrieved_at=now,
            )
            for p in items
            if isinstance(p, dict) and p.get("mal_id")
        ]

    async def search_studios(self, query: str, limit: int) -> list[EntitySummaryRecord]:
        items = await self._get("/producers", {"q": query, "limit": str(max(1, min(limit, 25)))}) or []
        now = utc_now()
        out = []
        for p in items:
            if not isinstance(p, dict) or not p.get("mal_id"):
                continue
            name = next(
                (t.get("title") for t in (p.get("titles") or []) if isinstance(t, dict) and t.get("title")), "?"
            )
            out.append(
                EntitySummaryRecord(
                    provider="jikan",
                    provider_id=str(p["mal_id"]),
                    kind="studio",
                    ref=make_ref("jikan", "studio", p["mal_id"]),
                    url=p.get("url") or "",
                    name=name,
                    image=_image(p),
                    retrieved_at=now,
                )
            )
        return out

    async def search_characters(self, query: str, limit: int) -> list[EntitySummaryRecord]:
        items = await self._get("/characters", {"q": query, "limit": str(max(1, min(limit, 25)))}) or []
        now = utc_now()
        return [
            EntitySummaryRecord(
                provider="jikan",
                provider_id=str(c["mal_id"]),
                kind="character",
                ref=make_ref("jikan", "character", c["mal_id"]),
                url=c.get("url") or "",
                name=c.get("name") or "?",
                native_name=c.get("name_kanji"),
                image=_image(c),
                retrieved_at=now,
            )
            for c in items
            if isinstance(c, dict) and c.get("mal_id")
        ]

    async def get_person(self, provider_id: str) -> EntitySummaryRecord:
        p = await self._get(f"/people/{int(provider_id)}/full")
        if not isinstance(p, dict):
            raise SourceError("jikan", "not_found", "person not found", 404)
        works = []
        for key in ("anime", "manga"):
            for w in p.get(key) or []:
                m = (w or {}).get(key) or {}
                if m.get("mal_id"):
                    works.append(
                        RelationEdge(
                            relation=w.get("position") or "Credited",
                            target_ref=make_ref("jikan", key, m["mal_id"]),
                            target_title=m.get("title") or "?",
                            target_media_type=key,
                            target_cover=_image(m),
                            url=m.get("url"),
                            provider="jikan",
                        )
                    )
        voices = [
            RelationEdge(
                relation=f"Voice of {((v.get('character') or {}).get('name')) or '?'}",
                target_ref=make_ref("jikan", "anime", (v.get("anime") or {}).get("mal_id")),
                target_title=(v.get("anime") or {}).get("title") or "?",
                provider="jikan",
            )
            for v in (p.get("voices") or [])[:40]
            if isinstance(v, dict) and (v.get("anime") or {}).get("mal_id")
        ]
        bd = p.get("birthday")
        birth = FuzzyDate()
        if isinstance(bd, str) and len(bd) >= 10 and bd[:4].isdigit():
            birth = FuzzyDate(year=int(bd[:4]), month=int(bd[5:7]), day=int(bd[8:10]))
        return EntitySummaryRecord(
            provider="jikan",
            provider_id=str(p["mal_id"]),
            kind="person",
            ref=make_ref("jikan", "person", p["mal_id"]),
            url=p.get("url") or "",
            name=p.get("name") or "?",
            native_name=" ".join(x for x in (p.get("family_name"), p.get("given_name")) if x) or None,
            alternative_names=[a for a in (p.get("alternate_names") or []) if isinstance(a, str)],
            description=clean_text(p.get("about")),
            image=_image(p),
            birth_date=birth,
            works=works[:60],
            voice_roles=voices,
            retrieved_at=utc_now(),
        )

    async def get_studio(self, provider_id: str) -> EntitySummaryRecord:
        p = await self._get(f"/producers/{int(provider_id)}/full")
        if not isinstance(p, dict):
            raise SourceError("jikan", "not_found", "studio not found", 404)
        name = next((t.get("title") for t in (p.get("titles") or []) if isinstance(t, dict) and t.get("title")), "?")
        return EntitySummaryRecord(
            provider="jikan",
            provider_id=str(p["mal_id"]),
            kind="studio",
            ref=make_ref("jikan", "studio", p["mal_id"]),
            url=p.get("url") or "",
            name=name,
            description=clean_text(p.get("about")),
            image=_image(p),
            retrieved_at=utc_now(),
        )

    async def get_character(self, provider_id: str) -> EntitySummaryRecord:
        c = await self._get(f"/characters/{int(provider_id)}/full")
        if not isinstance(c, dict):
            raise SourceError("jikan", "not_found", "character not found", 404)
        works = []
        for key in ("anime", "manga"):
            for w in c.get(key) or []:
                m = (w or {}).get(key) or {}
                if m.get("mal_id"):
                    works.append(
                        RelationEdge(
                            relation=w.get("role") or "Appears",
                            target_title=m.get("title") or "?",
                            target_ref=make_ref("jikan", key, m["mal_id"]),
                            target_media_type=key,
                            target_cover=_image(m),
                            url=m.get("url"),
                            provider="jikan",
                        )
                    )
        return EntitySummaryRecord(
            provider="jikan",
            provider_id=str(c["mal_id"]),
            kind="character",
            ref=make_ref("jikan", "character", c["mal_id"]),
            url=c.get("url") or "",
            name=c.get("name") or "?",
            native_name=c.get("name_kanji"),
            alternative_names=[n for n in (c.get("nicknames") or []) if n],
            description=clean_text(c.get("about")),
            image=_image(c),
            works=works,
            retrieved_at=utc_now(),
        )

    async def health_check(self) -> None:
        res = await self.http.request_json("jikan", "GET", f"{BASE}/anime/1", use_cache=False)
        if not isinstance(res.data, dict) or "data" not in res.data:
            raise SourceError("jikan", "bad_response", "unexpected health response")
