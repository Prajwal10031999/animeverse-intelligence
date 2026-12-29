"""AniList GraphQL adapter (https://docs.anilist.co). Public data, no auth. 90 req/min documented."""

from __future__ import annotations

import logging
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
from ..resolution.classify import anilist_content_type, anilist_status
from .base import Capabilities, SourceAdapter, SourceInfo, as_int, clean_text, safe_image

log = logging.getLogger(__name__)
ENDPOINT = "https://graphql.anilist.co"

_CORE = """
  id idMal type format status(version: 2) countryOfOrigin isAdult source
  title { romaji english native userPreferred } synonyms
  startDate { year month day } endDate { year month day } season seasonYear
  episodes duration chapters volumes
  coverImage { large extraLarge } bannerImage genres siteUrl
  description(asHtml: false)
"""
_FULL_EXTRA = """
  tags { name rank isMediaSpoiler isGeneralSpoiler }
  averageScore meanScore popularity favourites
  nextAiringEpisode { episode airingAt }
  externalLinks { site url type }
  studios { edges { isMain node { id name isAnimationStudio siteUrl } } }
  staff(perPage: 25, sort: [RELEVANCE]) { edges { role node { id name { full native } siteUrl } } }
  relations { edges { relationType(version: 2) node {
      id idMal type format status(version: 2) title { userPreferred romaji english native }
      startDate { year } siteUrl coverImage { large } } } }
  characters(perPage: 18, sort: [ROLE, RELEVANCE]) { edges { role
      node { id name { full native } image { large } siteUrl }
      voiceActors(language: JAPANESE) { id name { full native } siteUrl } } }
"""
SEARCH_QUERY = (
    "query ($q: String, $type: MediaType, $n: Int) { Page(page: 1, perPage: $n) { "
    "media(search: $q, type: $type, sort: [SEARCH_MATCH]) {" + _CORE + "} } }"
)
MEDIA_QUERY = "query ($id: Int, $type: MediaType) { Media(id: $id, type: $type) {" + _CORE + _FULL_EXTRA + "} }"
MEDIA_BY_MAL_QUERY = "query ($mal: Int, $type: MediaType) { Media(idMal: $mal, type: $type) {" + _CORE + "} }"
MEDIA_QUERY_MINIMAL = "query ($id: Int, $type: MediaType) { Media(id: $id, type: $type) {" + _CORE + "} }"
TRENDING_QUERY = (
    "query ($type: MediaType, $n: Int) { Page(page: 1, perPage: $n) { "
    "media(type: $type, sort: [TRENDING_DESC], isAdult: false) {" + _CORE + "} } }"
)
STAFF_SEARCH = """query ($q: String, $n: Int) { Page(page: 1, perPage: $n) { staff(search: $q) {
  id name { full native alternative } primaryOccupations siteUrl image { large } } } }"""
STUDIO_SEARCH = """query ($q: String, $n: Int) { Page(page: 1, perPage: $n) { studios(search: $q) {
  id name isAnimationStudio siteUrl } } }"""
CHARACTER_SEARCH = """query ($q: String, $n: Int) { Page(page: 1, perPage: $n) { characters(search: $q) {
  id name { full native alternative } image { large } siteUrl
  media(perPage: 2, sort: [POPULARITY_DESC]) { nodes { id type title { userPreferred } } } } } }"""
STAFF_QUERY = """query ($id: Int) { Staff(id: $id) {
  id name { full native alternative } description(asHtml: false) primaryOccupations
  dateOfBirth { year month day } homeTown siteUrl image { large }
  staffMedia(perPage: 40, sort: [POPULARITY_DESC]) { edges { staffRole node {
     id type format title { userPreferred } startDate { year } siteUrl coverImage { large } } } }
  characters(perPage: 25, sort: [FAVOURITES_DESC]) { edges { role node { id name { full } siteUrl }
     media { nodes { id type title { userPreferred } } } } } } }"""
STUDIO_QUERY = """query ($id: Int) { Studio(id: $id) {
  id name isAnimationStudio siteUrl
  media(sort: [START_DATE_DESC], perPage: 40) { edges { isMainStudio node {
     id type format title { userPreferred } startDate { year } siteUrl coverImage { large } } } } } }"""
CHARACTER_QUERY = """query ($id: Int) { Character(id: $id) {
  id name { full native alternative } description(asHtml: false) image { large } siteUrl
  media(perPage: 25, sort: [POPULARITY_DESC]) { edges { characterRole
     voiceActors(language: JAPANESE) { id name { full } siteUrl }
     node { id type format title { userPreferred } startDate { year } siteUrl coverImage { large } } } } } }"""


def _date(d: Any) -> FuzzyDate:
    if not isinstance(d, dict):
        return FuzzyDate()
    return FuzzyDate(year=as_int(d.get("year")), month=as_int(d.get("month")), day=as_int(d.get("day")))


def _media_kind(t: Any) -> str:
    return "anime" if t == "ANIME" else "manga"


class AniListAdapter(SourceAdapter):
    info = SourceInfo(
        id="anilist",
        name="AniList",
        kind="graphql",
        base_url=ENDPOINT,
        auth="none (public data)",
        capabilities=Capabilities(people=True, studios=True, characters=True, relations=True, cross_ids=True),
        rate_limit="90 requests/min (30 when degraded); client limited to ~80/min",
        attribution="Data from AniList (anilist.co). AnimeVerse is unofficial and not affiliated with AniList.",
        policy_url="https://docs.anilist.co/guide/terms-of-use",
        notes=["No hoarding / mass collection; not used as a data store (cache TTL 6 h)."],
    )

    async def _gql(self, query: str, variables: dict[str, Any], use_cache: bool = True) -> dict[str, Any]:
        res = await self.http.request_json(
            "anilist", "POST", ENDPOINT, json_body={"query": query, "variables": variables}, use_cache=use_cache
        )
        body = res.data
        if not isinstance(body, dict):
            raise SourceError("anilist", "bad_response", "unexpected response shape")
        errors = body.get("errors") or []
        data = body.get("data")
        if errors:
            statuses = {e.get("status") for e in errors if isinstance(e, dict)}
            msg = "; ".join(str(e.get("message", ""))[:120] for e in errors if isinstance(e, dict))
            if 404 in statuses:
                raise SourceError("anilist", "not_found", "record not found", 404)
            if 429 in statuses:
                raise SourceError("anilist", "rate_limited", "rate limit reached", 429)
            if not isinstance(data, dict) or all(v is None for v in data.values()):
                raise SourceError("anilist", "query_error", f"GraphQL error: {msg}", res.status)
            log.warning("anilist partial response: %s", msg)  # partial data is still usable
        if not isinstance(data, dict):
            raise SourceError("anilist", "bad_response", "response has no data")
        return data

    # ------------------------------------------------------------------ parsing
    def parse_media(self, m: dict[str, Any], detail: str, retrieved_at: str) -> SourceRecord:
        if not isinstance(m, dict) or as_int(m.get("id")) is None:
            raise SourceError("anilist", "bad_response", "media record without id")
        kind = _media_kind(m.get("type"))
        t = m.get("title") or {}
        preferred = t.get("english") or t.get("userPreferred") or t.get("romaji") or t.get("native") or "Untitled"
        tags = [
            Tag(
                name=str(x.get("name")),
                rank=as_int(x.get("rank")),
                is_spoiler=bool(x.get("isMediaSpoiler") or x.get("isGeneralSpoiler")),
            )
            for x in (m.get("tags") or [])
            if isinstance(x, dict) and x.get("name")
        ]
        staff = []
        for e in (m.get("staff") or {}).get("edges") or []:
            node = (e or {}).get("node") or {}
            if node.get("id") is None:
                continue
            staff.append(
                PersonCredit(
                    ref=make_ref("anilist", "person", node["id"]),
                    name=(node.get("name") or {}).get("full") or "Unknown",
                    native_name=(node.get("name") or {}).get("native"),
                    role=e.get("role") or "Staff",
                    url=node.get("siteUrl"),
                    provider="anilist",
                )
            )
        orgs = []
        for e in (m.get("studios") or {}).get("edges") or []:
            node = (e or {}).get("node") or {}
            if node.get("id") is None:
                continue
            orgs.append(
                OrgCredit(
                    ref=make_ref("anilist", "studio", node["id"]),
                    name=node.get("name") or "Unknown",
                    role="animation_studio" if node.get("isAnimationStudio") else "producer",
                    is_main=bool(e.get("isMain")),
                    url=node.get("siteUrl"),
                    provider="anilist",
                )
            )
        relations = []
        for e in (m.get("relations") or {}).get("edges") or []:
            node = (e or {}).get("node") or {}
            if node.get("id") is None:
                continue
            nk = _media_kind(node.get("type"))
            nt = node.get("title") or {}
            relations.append(
                RelationEdge(
                    relation=e.get("relationType") or "OTHER",
                    target_ref=make_ref("anilist", nk, node["id"]),
                    target_title=nt.get("english") or nt.get("userPreferred") or nt.get("romaji") or "Untitled",
                    target_media_type=nk,
                    target_format=node.get("format"),
                    target_year=as_int((node.get("startDate") or {}).get("year")),
                    target_status=node.get("status"),
                    target_cover=safe_image((node.get("coverImage") or {}).get("large")),
                    target_mal_id=str(node["idMal"]) if as_int(node.get("idMal")) else None,
                    url=node.get("siteUrl"),
                    provider="anilist",
                )
            )
        characters = []
        for e in (m.get("characters") or {}).get("edges") or []:
            node = (e or {}).get("node") or {}
            if node.get("id") is None:
                continue
            vas = [
                PersonCredit(
                    ref=make_ref("anilist", "person", va["id"]),
                    name=(va.get("name") or {}).get("full") or "Unknown",
                    native_name=(va.get("name") or {}).get("native"),
                    role="Voice actor (Japanese)",
                    url=va.get("siteUrl"),
                    provider="anilist",
                )
                for va in (e.get("voiceActors") or [])
                if isinstance(va, dict) and va.get("id") is not None
            ]
            characters.append(
                CharacterRef(
                    ref=make_ref("anilist", "character", node["id"]),
                    name=(node.get("name") or {}).get("full") or "?",
                    native_name=(node.get("name") or {}).get("native"),
                    role=e.get("role"),
                    image=safe_image((node.get("image") or {}).get("large")),
                    url=node.get("siteUrl"),
                    voice_actors=vas,
                    provider="anilist",
                )
            )
        scores = []
        if as_int(m.get("averageScore")) is not None:
            scores.append(
                Score(label="AniList average score", value=float(m["averageScore"]), scale=100, provider="anilist")
            )
        nae = m.get("nextAiringEpisode")
        return SourceRecord(
            provider="anilist",
            provider_id=str(m["id"]),
            media_type=MediaType(kind),
            ref=make_ref("anilist", kind, m["id"]),
            url=m.get("siteUrl") or f"https://anilist.co/{kind}/{m['id']}",
            titles=Titles(
                preferred=preferred,
                romaji=t.get("romaji"),
                english=t.get("english"),
                native=t.get("native"),
                synonyms=[s for s in (m.get("synonyms") or []) if isinstance(s, str)],
            ),
            content_type=anilist_content_type(m.get("format"), m.get("countryOfOrigin")),
            format_raw=m.get("format"),
            country=m.get("countryOfOrigin"),
            status=anilist_status(m.get("status")),
            status_raw=m.get("status"),
            start_date=_date(m.get("startDate")),
            end_date=_date(m.get("endDate")),
            season=(
                f"{m.get('season')} {m.get('seasonYear')}".title() if m.get("season") and m.get("seasonYear") else None
            ),
            episodes=as_int(m.get("episodes")),
            episode_minutes=as_int(m.get("duration")),
            chapters=as_int(m.get("chapters")),
            volumes=as_int(m.get("volumes")),
            source_material=m.get("source"),
            synopsis=clean_text(m.get("description")),
            genres=[g for g in (m.get("genres") or []) if isinstance(g, str)],
            tags=tags,
            cover_url=safe_image(
                (m.get("coverImage") or {}).get("extraLarge") or (m.get("coverImage") or {}).get("large")
            ),
            banner_url=safe_image(m.get("bannerImage")),
            is_adult=bool(m.get("isAdult")),
            staff=staff,
            organizations=orgs,
            relations=relations,
            characters=characters,
            scores=scores,
            cross_ids=CrossIds(anilist=str(m["id"]), mal=str(m["idMal"]) if as_int(m.get("idMal")) else None),
            external_links=[
                {"site": str(x.get("site")), "url": str(x.get("url"))}
                for x in (m.get("externalLinks") or [])
                if isinstance(x, dict) and str(x.get("url", "")).startswith("https://")
            ],
            next_episode={"episode": nae.get("episode"), "airing_at": nae.get("airingAt")}
            if isinstance(nae, dict)
            else None,
            retrieved_at=retrieved_at,
            detail_level=detail,
        )

    # ------------------------------------------------------------------ interface
    async def search(self, query: str, media_type: str | None, limit: int) -> list[SourceRecord]:
        variables: dict[str, Any] = {"q": query, "n": max(1, min(limit, 25))}
        if media_type in ("anime", "manga"):
            variables["type"] = media_type.upper()
        data = await self._gql(SEARCH_QUERY, variables)
        media = ((data.get("Page") or {}).get("media")) or []
        now = utc_now()
        out = []
        for m in media:
            if isinstance(m, dict) and not m.get("isAdult"):
                try:
                    out.append(self.parse_media(m, "search", now))
                except SourceError:
                    continue
        return out

    async def get_entity(self, kind: str, provider_id: str) -> SourceRecord:
        if not provider_id.isdigit():
            raise SourceError("anilist", "not_found", "AniList ids are numeric", 404)
        variables = {"id": int(provider_id), "type": kind.upper()}
        try:
            data = await self._gql(MEDIA_QUERY, variables)
            detail = "full"
        except SourceError as exc:
            if exc.kind != "query_error":
                raise
            log.warning("anilist full query failed (%s); retrying minimal query", exc.message)
            data = await self._gql(MEDIA_QUERY_MINIMAL, variables)
            detail = "partial"
        media = data.get("Media")
        if not isinstance(media, dict):
            raise SourceError("anilist", "not_found", "record not found", 404)
        rec = self.parse_media(media, detail, utc_now())
        rec.raw = media
        return rec

    async def find_by_mal(self, kind: str, mal_id: str) -> SourceRecord | None:
        """AniList lookup by MyAnimeList id (AniList's own idMal field)."""
        try:
            data = await self._gql(MEDIA_BY_MAL_QUERY, {"mal": int(mal_id), "type": kind.upper()})
        except SourceError as exc:
            if exc.kind == "not_found":
                return None
            raise
        media = data.get("Media")
        return self.parse_media(media, "search", utc_now()) if isinstance(media, dict) else None

    async def trending(self, media_type: str, limit: int = 10) -> list[SourceRecord]:
        data = await self._gql(TRENDING_QUERY, {"type": media_type.upper(), "n": max(1, min(limit, 20))})
        now = utc_now()
        return [
            self.parse_media(m, "search", now)
            for m in ((data.get("Page") or {}).get("media") or [])
            if isinstance(m, dict) and m.get("id")
        ]

    async def search_people(self, query: str, limit: int) -> list[EntitySummaryRecord]:
        data = await self._gql(STAFF_SEARCH, {"q": query, "n": max(1, min(limit, 25))})
        now = utc_now()
        return [
            EntitySummaryRecord(
                provider="anilist",
                provider_id=str(s["id"]),
                kind="person",
                ref=make_ref("anilist", "person", s["id"]),
                url=s.get("siteUrl") or f"https://anilist.co/staff/{s['id']}",
                name=(s.get("name") or {}).get("full") or "?",
                native_name=(s.get("name") or {}).get("native"),
                alternative_names=[a for a in ((s.get("name") or {}).get("alternative") or []) if a],
                image=safe_image((s.get("image") or {}).get("large")),
                occupations=[o for o in (s.get("primaryOccupations") or []) if isinstance(o, str)],
                retrieved_at=now,
            )
            for s in ((data.get("Page") or {}).get("staff") or [])
            if isinstance(s, dict) and s.get("id")
        ]

    async def search_studios(self, query: str, limit: int) -> list[EntitySummaryRecord]:
        data = await self._gql(STUDIO_SEARCH, {"q": query, "n": max(1, min(limit, 25))})
        now = utc_now()
        return [
            EntitySummaryRecord(
                provider="anilist",
                provider_id=str(s["id"]),
                kind="studio",
                ref=make_ref("anilist", "studio", s["id"]),
                url=s.get("siteUrl") or f"https://anilist.co/studio/{s['id']}",
                name=s.get("name") or "?",
                is_animation_studio=s.get("isAnimationStudio"),
                retrieved_at=now,
            )
            for s in ((data.get("Page") or {}).get("studios") or [])
            if isinstance(s, dict) and s.get("id")
        ]

    async def search_characters(self, query: str, limit: int) -> list[EntitySummaryRecord]:
        data = await self._gql(CHARACTER_SEARCH, {"q": query, "n": max(1, min(limit, 25))})
        now = utc_now()
        out = []
        for c in (data.get("Page") or {}).get("characters") or []:
            if not isinstance(c, dict) or not c.get("id"):
                continue
            works = [
                RelationEdge(
                    relation="APPEARS_IN",
                    target_ref=make_ref("anilist", _media_kind(n.get("type")), n["id"]),
                    target_title=(n.get("title") or {}).get("userPreferred") or "?",
                    target_media_type=_media_kind(n.get("type")),
                    provider="anilist",
                )
                for n in ((c.get("media") or {}).get("nodes") or [])
                if isinstance(n, dict) and n.get("id")
            ]
            out.append(
                EntitySummaryRecord(
                    provider="anilist",
                    provider_id=str(c["id"]),
                    kind="character",
                    ref=make_ref("anilist", "character", c["id"]),
                    url=c.get("siteUrl") or f"https://anilist.co/character/{c['id']}",
                    name=(c.get("name") or {}).get("full") or "?",
                    native_name=(c.get("name") or {}).get("native"),
                    image=safe_image((c.get("image") or {}).get("large")),
                    works=works,
                    retrieved_at=now,
                )
            )
        return out

    def _works(self, edges: list, role_key: str, main_key: str | None = None) -> list[RelationEdge]:
        works = []
        for e in edges or []:
            node = (e or {}).get("node") or {}
            if node.get("id") is None:
                continue
            nk = _media_kind(node.get("type"))
            role = e.get(role_key) or ("Main studio" if main_key and e.get(main_key) else "Credited")
            works.append(
                RelationEdge(
                    relation=str(role),
                    target_ref=make_ref("anilist", nk, node["id"]),
                    target_title=(node.get("title") or {}).get("userPreferred") or "?",
                    target_media_type=nk,
                    target_format=node.get("format"),
                    target_year=as_int((node.get("startDate") or {}).get("year")),
                    target_cover=safe_image((node.get("coverImage") or {}).get("large")),
                    url=node.get("siteUrl"),
                    provider="anilist",
                )
            )
        return works

    async def get_person(self, provider_id: str) -> EntitySummaryRecord:
        data = await self._gql(STAFF_QUERY, {"id": int(provider_id)})
        s = data.get("Staff")
        if not isinstance(s, dict):
            raise SourceError("anilist", "not_found", "person not found", 404)
        voice = []
        for e in (s.get("characters") or {}).get("edges") or []:
            node = (e or {}).get("node") or {}
            media = ((node.get("media") or {}).get("nodes") or [{}])[0] or {}
            if node.get("id") is None:
                continue
            voice.append(
                RelationEdge(
                    relation=f"Voice of {(node.get('name') or {}).get('full', '?')}",
                    target_ref=make_ref("anilist", "character", node["id"]),
                    target_title=(media.get("title") or {}).get("userPreferred") or "?",
                    url=node.get("siteUrl"),
                    provider="anilist",
                )
            )
        return EntitySummaryRecord(
            provider="anilist",
            provider_id=str(s["id"]),
            kind="person",
            ref=make_ref("anilist", "person", s["id"]),
            url=s.get("siteUrl") or f"https://anilist.co/staff/{s['id']}",
            name=(s.get("name") or {}).get("full") or "?",
            native_name=(s.get("name") or {}).get("native"),
            alternative_names=[a for a in ((s.get("name") or {}).get("alternative") or []) if a],
            description=clean_text(s.get("description")),
            image=safe_image((s.get("image") or {}).get("large")),
            occupations=[o for o in (s.get("primaryOccupations") or []) if isinstance(o, str)],
            birth_date=_date(s.get("dateOfBirth")),
            home_town=s.get("homeTown"),
            works=self._works((s.get("staffMedia") or {}).get("edges"), "staffRole"),
            voice_roles=voice,
            retrieved_at=utc_now(),
        )

    async def get_studio(self, provider_id: str) -> EntitySummaryRecord:
        data = await self._gql(STUDIO_QUERY, {"id": int(provider_id)})
        s = data.get("Studio")
        if not isinstance(s, dict):
            raise SourceError("anilist", "not_found", "studio not found", 404)
        return EntitySummaryRecord(
            provider="anilist",
            provider_id=str(s["id"]),
            kind="studio",
            ref=make_ref("anilist", "studio", s["id"]),
            url=s.get("siteUrl") or f"https://anilist.co/studio/{s['id']}",
            name=s.get("name") or "?",
            is_animation_studio=s.get("isAnimationStudio"),
            works=self._works((s.get("media") or {}).get("edges"), "_none", "isMainStudio"),
            retrieved_at=utc_now(),
        )

    async def get_character(self, provider_id: str) -> EntitySummaryRecord:
        data = await self._gql(CHARACTER_QUERY, {"id": int(provider_id)})
        c = data.get("Character")
        if not isinstance(c, dict):
            raise SourceError("anilist", "not_found", "character not found", 404)
        edges = (c.get("media") or {}).get("edges") or []
        works = self._works(edges, "characterRole")
        voice = []
        for e in edges:
            for va in (e or {}).get("voiceActors") or []:
                if (
                    isinstance(va, dict)
                    and va.get("id")
                    and not any(v.target_ref.endswith(f":{va['id']}") for v in voice if v.target_ref)
                ):
                    voice.append(
                        RelationEdge(
                            relation="Voice actor (Japanese)",
                            target_ref=make_ref("anilist", "person", va["id"]),
                            target_title=(va.get("name") or {}).get("full") or "?",
                            url=va.get("siteUrl"),
                            provider="anilist",
                        )
                    )
        return EntitySummaryRecord(
            provider="anilist",
            provider_id=str(c["id"]),
            kind="character",
            ref=make_ref("anilist", "character", c["id"]),
            url=c.get("siteUrl") or f"https://anilist.co/character/{c['id']}",
            name=(c.get("name") or {}).get("full") or "?",
            native_name=(c.get("name") or {}).get("native"),
            alternative_names=[a for a in ((c.get("name") or {}).get("alternative") or []) if a],
            description=clean_text(c.get("description")),
            image=safe_image((c.get("image") or {}).get("large")),
            works=works,
            voice_roles=voice,
            retrieved_at=utc_now(),
        )

    async def health_check(self) -> None:
        await self._gql("query { Media(id: 1, type: ANIME) { id } }", {}, use_cache=False)
