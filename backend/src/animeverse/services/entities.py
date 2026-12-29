"""Entity service: fetch a work from its primary provider, follow provider-declared IDs to the other providers,
match Wikipedia through the MCP server, reconcile fields, persist evidence, and build the detail bundle."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from ..db import Database, utc_now
from ..db.repository import EntityRepository
from ..evidence.evidence import PROVIDER_NAMES, confidence
from ..http import SourceError, within_budget
from ..models.domain import ANIME_TYPES, CONTENT_LABELS, ContentType, RelationEdge, SourceRecord, parse_ref
from ..resolution.reconcile import reconcile
from ..sources.registry import SourceRegistry

log = logging.getLogger(__name__)
# Time budgets for opening a title: the primary record may take a little longer; extra sources are optional.
PRIMARY_BUDGET = 20.0
SECONDARY_BUDGET = 10.0
WIKIPEDIA_BUDGET = 15.0
CREATOR_ROLE_WORDS = ("story", "art", "original", "creator", "author", "illustrat", "writer")
ADAPTATION_RELATIONS = {"ADAPTATION", "SOURCE", "ALTERNATIVE"}
MEDIA_WORD = {
    ContentType.manhwa: "manhwa",
    ContentType.manhua: "manhua",
    ContentType.webtoon: "webtoon",
    ContentType.light_novel: "light novel",
    ContentType.novel: "novel",
    ContentType.web_novel: "web novel",
}


class EntityNotFound(Exception):
    pass


class ProviderDisabled(Exception):
    pass


def media_word(rec: SourceRecord) -> str:
    if rec.content_type in ANIME_TYPES:
        return "film" if rec.content_type == ContentType.anime_movie else "anime"
    return MEDIA_WORD.get(rec.content_type, "manga")


def creators_of(records: list[SourceRecord]) -> list[str]:
    names: list[str] = []
    for r in records:
        for p in r.staff:
            if any(w in p.role.lower() for w in CREATOR_ROLE_WORDS) and p.name not in names:
                names.append(p.name)
    return names


class EntityService:
    def __init__(self, db: Database, registry: SourceRegistry):
        self.db = db
        self.repo = EntityRepository(db)
        self.registry = registry

    # ------------------------------------------------------------------ gathering
    async def gather(self, ref: str) -> tuple[SourceRecord, list[SourceRecord], list[dict[str, Any]]]:
        provider, kind, pid = parse_ref(ref)
        if provider == "wikipedia" or kind not in ("anime", "manga"):
            raise EntityNotFound("Not a work reference")
        if not self.registry.is_enabled(provider):
            raise ProviderDisabled(f"{PROVIDER_NAMES.get(provider, provider)} is disabled in Sources settings")
        adapter = self.registry.adapters[provider]
        http = self.registry.http
        try:
            primary = await within_budget(
                http, provider, PRIMARY_BUDGET, lambda: adapter.get_entity(kind, pid)
            )
        except SourceError as exc:
            if exc.kind == "not_found":
                raise EntityNotFound(exc.message) from None
            raise
        records: dict[str, SourceRecord] = {primary.ref: primary}
        statuses: list[dict[str, Any]] = [{"provider": provider, "status": "ok", "role": "primary"}]
        anilist_id = primary.cross_ids.anilist
        mal_id = primary.cross_ids.mal

        async def attempt(name: str, factory):
            if not self.registry.is_enabled(name):
                statuses.append({"provider": name, "status": "disabled"})
                return None
            try:
                rec = await within_budget(http, name, SECONDARY_BUDGET, factory)
            except SourceError as exc:
                statuses.append({"provider": name, "status": "error", "error": exc.public()})
                return None
            statuses.append({"provider": name, "status": "ok" if rec else "no_match"})
            return rec

        # Step 1: make sure we know the AniList and MAL ids (both are provider-declared).
        if provider != "anilist" and anilist_id:
            rec = await attempt("anilist", lambda: self.registry.adapters["anilist"].get_entity(kind, anilist_id))
            if rec:
                records[rec.ref] = rec
                mal_id = mal_id or rec.cross_ids.mal
        elif provider != "anilist" and mal_id:
            found = await attempt("anilist", lambda: self.registry.adapters["anilist"].find_by_mal(kind, mal_id))
            if found:
                full = await attempt(
                    "anilist", lambda: self.registry.adapters["anilist"].get_entity(kind, found.provider_id)
                )
                records[(full or found).ref] = full or found
                anilist_id = found.provider_id
        # Step 2: other providers in parallel (one request chain per provider).
        jobs = []
        if provider != "jikan" and mal_id:
            jobs.append(attempt("jikan", lambda: self.registry.adapters["jikan"].get_entity(kind, mal_id)))
        if provider != "kitsu":
            kitsu_id = next((r.cross_ids.kitsu for r in records.values() if r.cross_ids.kitsu), None)
            if kitsu_id:
                jobs.append(attempt("kitsu", lambda: self.registry.adapters["kitsu"].get_entity(kind, kitsu_id)))
            elif mal_id:
                jobs.append(attempt("kitsu", lambda: self.registry.adapters["kitsu"].find_by_mal(kind, mal_id)))
        if provider != "mangadex" and kind == "manga" and (anilist_id or mal_id):
            titles = [t for t in (primary.titles.romaji, primary.titles.english, primary.titles.preferred) if t]
            jobs.append(
                attempt("mangadex", lambda: self.registry.adapters["mangadex"].find_linked(titles, anilist_id, mal_id))
            )
        for rec in await asyncio.gather(*jobs):
            if rec is not None and rec.media_type == primary.media_type:
                records.setdefault(rec.ref, rec)
        return primary, list(records.values()), statuses

    async def wiki_match(
        self, primary: SourceRecord, records: list[SourceRecord], statuses: list[dict[str, Any]]
    ) -> dict[str, Any] | None:
        if not self.registry.is_enabled("wikipedia"):
            statuses.append({"provider": "wikipedia", "status": "disabled"})
            return None
        titles: list[str] = []
        for r in records:
            for t in (r.titles.english, r.titles.romaji, r.titles.preferred, *r.titles.synonyms[:2]):
                if t and t not in titles:
                    titles.append(t)
        left = self.registry.http.cooling_down("wikipedia")
        if left:
            msg = f"skipped: it did not respond a moment ago (trying again in {int(left) + 1} s)"
            err = SourceError("wikipedia", "unavailable", msg)
            statuses.append({"provider": "wikipedia", "status": "error", "error": err.public()})
            return None
        try:
            m = await within_budget(
                self.registry.http,
                "wikipedia",
                WIKIPEDIA_BUDGET,
                lambda: self.registry.wikipedia.match_work(
                    titles, media_word(primary), creators_of(records), primary.start_date.year
                ),
            )
        except SourceError as exc:
            statuses.append({"provider": "wikipedia", "status": "error", "error": exc.public()})
            return None
        statuses.append({"provider": "wikipedia", "status": "ok" if m else "no_match"})
        if not m:
            return None
        return {
            "ref": f"wikipedia:page:{m.pageid}",
            "title": m.title,
            "pageid": m.pageid,
            "url": m.url,
            "extract": m.extract,
            "confidence": m.confidence,
            "match_reason": m.reason,
            "retrieved_at": m.retrieved_at,
            "license": "CC BY-SA 4.0",
        }

    # ------------------------------------------------------------------ bundle
    async def bundle(self, ref: str) -> dict[str, Any]:
        primary, records, statuses = await self.gather(ref)
        wiki = await self.wiki_match(primary, records, statuses)
        fields = reconcile(records)
        ct_value = fields["content_type"].value or primary.content_type.value
        ct = ContentType(ct_value)
        preferred = primary.titles.english or primary.titles.preferred
        entity_id = self.repo.save_work(primary, records, fields, wiki, preferred, ct.value)
        return self._build(entity_id, primary, records, fields, wiki, statuses, ct)

    def _build(
        self,
        entity_id: str,
        primary: SourceRecord,
        records: list[SourceRecord],
        fields,
        wiki,
        statuses,
        ct: ContentType,
    ) -> dict[str, Any]:
        def dedupe(items, key):
            seen, out = set(), []
            for it in items:
                k = key(it)
                if k not in seen:
                    seen.add(k)
                    out.append(it)
            return out

        staff = dedupe([s for r in records for s in r.staff], lambda s: (s.name.lower(), s.role.lower()))
        orgs = dedupe([o for r in records for o in r.organizations], lambda o: (o.name.lower(), o.role))
        # characters: AniList first (richer), then others with names not already present
        chars = dedupe(
            sorted([c for r in records for c in r.characters], key=lambda c: c.provider != "anilist"),
            lambda c: c.name.lower(),
        )
        relations: list[RelationEdge] = []
        seen_keys: set[tuple] = set()
        for rel in sorted([x for r in records for x in r.relations], key=lambda x: x.provider != "anilist"):
            # Same target = same provider ref, or same provider-declared MAL id. Titles are never used.
            keys = {("ref", rel.target_ref)}
            if rel.target_mal_id:
                keys.add(("mal", rel.target_media_type, rel.target_mal_id))
            if keys & seen_keys:
                continue
            seen_keys |= keys
            relations.append(rel)
        adaptations = [r for r in relations if r.relation in ADAPTATION_RELATIONS]
        related = [r for r in relations if r.relation not in ADAPTATION_RELATIONS]
        genres = []
        for r in records:
            for g in r.genres:
                if g not in genres:
                    genres.append(g)
        tags_safe = []
        for r in records:
            for t in r.tags:
                if t.name not in [x["name"] for x in tags_safe]:
                    tags_safe.append({"name": t.name, "is_spoiler": t.is_spoiler, "provider": r.provider})
        cover = next((r.cover_url for r in sorted(records, key=lambda r: r.provider != "anilist") if r.cover_url), None)
        timeline = self._timeline(primary, fields, relations)
        missing = [f for f in ("start_date", "status", "content_type") if fields[f].value is None]
        if primary.media_type.value == "anime" and fields["episodes"].value is None:
            missing.append("episodes")
        if primary.media_type.value == "manga" and fields["chapters"].value is None:
            missing.append("chapters")
        if not staff:
            missing.append("staff")
        conf = confidence(records, fields, wiki["confidence"] if wiki else None)
        return {
            "entity_id": entity_id,
            "ref": primary.ref,
            "media_type": primary.media_type.value,
            "content_type": ct.value,
            "content_label": CONTENT_LABELS[ct],
            "titles": {
                "preferred": primary.titles.english or primary.titles.preferred,
                "english": fields["english_title"].display,
                "romaji": fields["romaji_title"].display,
                "native": fields["native_title"].display,
                "alternatives": dedupe([t for r in records for t in r.titles.all()], lambda t: t.lower())[:25],
            },
            "cover_url": cover,
            "banner_url": primary.banner_url,
            "fields": {k: v.model_dump() for k, v in fields.items()},
            "synopses": [
                {
                    "provider": r.provider,
                    "provider_name": PROVIDER_NAMES[r.provider],
                    "text": r.synopsis,
                    "url": r.url,
                    "retrieved_at": r.retrieved_at,
                }
                for r in records
                if r.synopsis
            ],
            "background": [
                {"provider": r.provider, "text": r.background, "url": r.url} for r in records if r.background
            ],
            "genres": genres,
            "tags": tags_safe[:30],
            "staff": [s.model_dump() for s in staff],
            "organizations": [o.model_dump() for o in orgs],
            "characters": [c.model_dump() for c in chars[:30]],
            "adaptations": [a.model_dump() for a in adaptations],
            "related": [r.model_dump() for r in related],
            "scores": [s.model_dump() for r in records for s in r.scores],
            "next_episode": primary.next_episode,
            "external_links": dedupe([link for r in records for link in r.external_links], lambda x: x["url"])[:20],
            "wikipedia": wiki,
            "timeline": timeline,
            "sources": [
                {
                    "provider": r.provider,
                    "provider_name": PROVIDER_NAMES[r.provider],
                    "ref": r.ref,
                    "url": r.url,
                    "retrieved_at": r.retrieved_at,
                    "detail_level": r.detail_level,
                    "link_method": "primary" if r.ref == primary.ref else "cross_id",
                }
                for r in records
            ],
            "provider_status": statuses,
            "missing_fields": missing,
            "confidence": conf,
            "last_checked": max(r.retrieved_at for r in records),
            "generated_at": utc_now(),
            "is_adult": any(r.is_adult for r in records),
        }

    @staticmethod
    def _timeline(primary: SourceRecord, fields, relations: list[RelationEdge]) -> list[dict[str, Any]]:
        events = []
        sd, ed = fields["start_date"], fields["end_date"]
        label = CONTENT_LABELS.get(primary.content_type, "Work")
        if sd.value:
            events.append(
                {
                    "date": sd.value,
                    "label": f"{label} begins",
                    "title": primary.titles.preferred,
                    "ref": primary.ref,
                    "provider": sd.provider,
                    "url": sd.source_url,
                    "is_self": True,
                }
            )
        if ed.value:
            events.append(
                {
                    "date": ed.value,
                    "label": f"{label} ends",
                    "title": primary.titles.preferred,
                    "ref": primary.ref,
                    "provider": ed.provider,
                    "url": ed.source_url,
                    "is_self": True,
                }
            )
        for rel in relations:
            if rel.target_year:
                events.append(
                    {
                        "date": str(rel.target_year),
                        "label": f"{rel.relation.replace('_', ' ').title()}"
                        f" ({rel.target_format or rel.target_media_type or 'work'})",
                        "title": rel.target_title,
                        "ref": rel.target_ref,
                        "provider": rel.provider,
                        "url": rel.url,
                        "is_self": False,
                    }
                )
        return sorted(events, key=lambda e: e["date"])

    # ------------------------------------------------------------------ relation graph
    async def relation_graph(self, ref: str, depth: int = 1) -> dict[str, Any]:
        bundle = await self.bundle(ref)
        nodes = {
            bundle["ref"]: {
                "ref": bundle["ref"],
                "title": bundle["titles"]["preferred"],
                "media_type": bundle["media_type"],
                "format": bundle["content_label"],
                "year": (bundle["fields"]["start_date"]["value"] or "")[:4] or None,
                "root": True,
            }
        }
        edges = []
        frontier = []
        for r in bundle["adaptations"] + bundle["related"]:
            if not r["target_ref"]:
                continue
            nodes.setdefault(
                r["target_ref"],
                {
                    "ref": r["target_ref"],
                    "title": r["target_title"],
                    "media_type": r["target_media_type"],
                    "format": r["target_format"],
                    "year": r["target_year"],
                    "root": False,
                },
            )
            edges.append(
                {"from": bundle["ref"], "to": r["target_ref"], "relation": r["relation"], "provider": r["provider"]}
            )
            if r["target_ref"].startswith("anilist:"):
                frontier.append(r["target_ref"])
        if depth >= 2:
            adapter = self.registry.adapters["anilist"]
            for nref in frontier[:8]:  # bounded expansion
                _, kind, pid = parse_ref(nref)
                try:
                    rec = await adapter.get_entity(kind, pid)
                except SourceError:
                    continue
                for rel in rec.relations:
                    if rel.target_ref and rel.relation in ADAPTATION_RELATIONS | {"SEQUEL", "PREQUEL"}:
                        nodes.setdefault(
                            rel.target_ref,
                            {
                                "ref": rel.target_ref,
                                "title": rel.target_title,
                                "media_type": rel.target_media_type,
                                "format": rel.target_format,
                                "year": rel.target_year,
                                "root": False,
                            },
                        )
                        edges.append(
                            {"from": nref, "to": rel.target_ref, "relation": rel.relation, "provider": "anilist"}
                        )
        return {
            "root": bundle["ref"],
            "nodes": list(nodes.values()),
            "edges": edges,
            "note": "Relationships are as declared by each provider; they are not inferred from titles.",
        }
