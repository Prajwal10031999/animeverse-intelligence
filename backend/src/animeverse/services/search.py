"""Universal search across enabled providers with cross-ID clustering and ambiguity detection."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from ..db import Database, utc_now
from ..evidence.evidence import PROVIDER_NAMES
from ..http import SourceError, within_budget
from ..models.domain import ANIME_TYPES, CONTENT_LABELS, EntitySummaryRecord, SourceRecord
from ..resolution.classify import matches_filter
from ..resolution.clustering import cluster
from ..resolution.normalize import best_similarity, normalize_whitespace
from ..sources.registry import SourceRegistry

WORK_FILTERS = ("all", "anime", "manga", "manhwa", "manhua", "webtoon", "light_novel", "web_novel")
ENTITY_FILTERS = ("character", "person", "studio")
FILTERS = WORK_FILTERS + ENTITY_FILTERS
REP_PRIORITY = ("anilist", "jikan", "kitsu", "mangadex")
AMBIGUITY_SIMILARITY = 0.9
# Each provider gets this long to answer a search; slower ones are reported and skipped, never waited for.
SEARCH_BUDGET = 9.0
SUGGEST_BUDGET = 5.0


def _filter_media_type(filt: str) -> str | None:
    if filt == "anime":
        return "anime"
    if filt in ("manga", "manhwa", "manhua", "webtoon", "light_novel", "web_novel"):
        return "manga"
    return None


def _fastest(adapters: list) -> list:
    """Type-ahead uses one source: AniList if enabled (fast GraphQL), else the first enabled one."""
    preferred = [a for a in adapters if a.id == "anilist"]
    return preferred or adapters[:1]


def _short(text: str | None, n: int = 260) -> str | None:
    if not text:
        return None
    t = normalize_whitespace(text)
    return t if len(t) <= n else t[: n - 1].rsplit(" ", 1)[0] + "…"


class SearchService:
    def __init__(self, db: Database, registry: SourceRegistry):
        self.db = db
        self.registry = registry

    def record_history(self, query: str, filt: str) -> None:
        self.db.execute(
            "INSERT INTO search_history(query, filter, created_at) VALUES (?,?,?)", (query, filt, utc_now())
        )
        # retention: keep the latest 200 searches
        self.db.execute(
            "DELETE FROM search_history WHERE id NOT IN (SELECT id FROM search_history ORDER BY id DESC LIMIT 200)"
        )

    async def search(self, query: str, filt: str = "all", limit: int = 12, fast: bool = False) -> dict[str, Any]:
        """fast=True (type-ahead suggestions) asks only the quickest enabled source, with a short budget."""
        started = time.monotonic()
        if filt in ENTITY_FILTERS:
            out = await self._search_entities(query, filt, limit, fast)
        else:
            out = await self._search_works(query, filt, limit, fast)
        out["took_ms"] = int((time.monotonic() - started) * 1000)
        out["query"], out["filter"] = query, filt
        return out

    async def _run(self, name: str, coro_factory, budget: float = SEARCH_BUDGET) -> tuple[str, Any, dict[str, Any]]:
        try:
            res = await within_budget(self.registry.http, name, budget, coro_factory)
            return name, res, {"provider": name, "status": "ok", "count": len(res)}
        except SourceError as exc:
            return name, [], {"provider": name, "status": "error", "error": exc.public()}

    async def _search_works(self, query: str, filt: str, limit: int, fast: bool = False) -> dict[str, Any]:
        media_type = _filter_media_type(filt)
        adapters = [
            a
            for a in self.registry.enabled_work_adapters()
            if media_type is None or media_type in a.info.capabilities.media_types
        ]
        if fast:
            adapters = _fastest(adapters)
        per_provider = max(5, min(limit, 15))
        budget = SUGGEST_BUDGET if fast else SEARCH_BUDGET
        results = await asyncio.gather(
            *[self._run(a.id, lambda a=a: a.search(query, media_type, per_provider), budget) for a in adapters]
        )
        statuses = [r[2] for r in results]
        for a in self.registry.adapters:
            if not self.registry.is_enabled(a):
                statuses.append({"provider": a, "status": "disabled"})
        records: list[SourceRecord] = []
        rank_of: dict[str, int] = {}
        for _name, recs, _ in results:
            for i, rec in enumerate(recs):
                if rec.is_adult:
                    continue
                records.append(rec)
                rank_of[rec.ref] = i
        items = []
        for group in cluster(records):
            rep = sorted(group, key=lambda r: (REP_PRIORITY.index(r.provider), -len(r.synopsis or "")))[0]
            ct = next(
                (
                    r.content_type
                    for r in sorted(group, key=lambda r: REP_PRIORITY.index(r.provider))
                    if r.content_type.value != "unknown"
                ),
                rep.content_type,
            )
            country = next((r.country for r in group if r.country), None)
            tag_names = [t.name for r in group for t in r.tags]
            if not matches_filter(ct, rep.media_type.value, country, tag_names, filt):
                continue
            titles = []
            for r in group:
                for t in r.titles.all():
                    if t not in titles:
                        titles.append(t)
            sim = best_similarity(query, titles)
            best_rank = min(rank_of.get(r.ref, 20) for r in group)
            score = round(sim + 0.04 * (len({r.provider for r in group}) - 1) + 0.12 / (1 + best_rank), 4)
            year = next(
                (
                    r.start_date.year
                    for r in sorted(group, key=lambda r: REP_PRIORITY.index(r.provider))
                    if r.start_date.year
                ),
                None,
            )
            items.append(
                {
                    "ref": rep.ref,
                    "title": rep.titles.english or rep.titles.preferred,
                    "original_title": rep.titles.native,
                    "romaji_title": rep.titles.romaji,
                    "alternative_titles": [t for t in titles if t not in (rep.titles.preferred, rep.titles.native)][:6],
                    "media_type": rep.media_type.value,
                    "content_type": ct.value,
                    "content_label": CONTENT_LABELS[ct],
                    "is_anime": ct in ANIME_TYPES,
                    "format": rep.format_raw,
                    "country": country,
                    "year": year,
                    "status": next((r.status.value for r in group if r.status.value != "unknown"), "unknown"),
                    "description": _short(
                        next(
                            (
                                r.synopsis
                                for r in sorted(group, key=lambda r: REP_PRIORITY.index(r.provider))
                                if r.synopsis
                            ),
                            None,
                        )
                    ),
                    "cover_url": next(
                        (
                            r.cover_url
                            for r in sorted(group, key=lambda r: REP_PRIORITY.index(r.provider))
                            if r.cover_url
                        ),
                        None,
                    ),
                    "episodes": next((r.episodes for r in group if r.episodes), None),
                    "chapters": next((r.chapters for r in group if r.chapters), None),
                    "sources": [
                        {
                            "provider": r.provider,
                            "provider_name": PROVIDER_NAMES[r.provider],
                            "ref": r.ref,
                            "url": r.url,
                        }
                        for r in group
                    ],
                    "similarity": sim,
                    "score": score,
                }
            )
        items.sort(key=lambda x: -x["score"])
        items = items[:limit]
        close = [i for i in items if i["similarity"] >= AMBIGUITY_SIMILARITY]
        ambiguous = len(close) >= 2
        return {
            "kind": "works",
            "results": items,
            "ambiguous": ambiguous,
            "ambiguity_note": (
                f"{len(close)} different works closely match this title. Choose the one you mean "
                "— adaptations are separate entries."
                if ambiguous
                else None
            ),
            "provider_status": statuses,
        }

    async def _search_entities(self, query: str, filt: str, limit: int, fast: bool = False) -> dict[str, Any]:
        method = {"person": "search_people", "studio": "search_studios", "character": "search_characters"}[filt]
        adapters = [
            a
            for a in self.registry.enabled_work_adapters()
            if getattr(a.info.capabilities, {"person": "people", "studio": "studios", "character": "characters"}[filt])
        ]
        if fast:
            adapters = _fastest(adapters)
        budget = SUGGEST_BUDGET if fast else SEARCH_BUDGET
        results = await asyncio.gather(
            *[self._run(a.id, lambda a=a: getattr(a, method)(query, limit), budget) for a in adapters]
        )
        items = []
        for _name, recs, _ in results:
            for r in recs:
                r: EntitySummaryRecord
                items.append(
                    {
                        "ref": r.ref,
                        "title": r.name,
                        "original_title": r.native_name,
                        "alternative_titles": r.alternative_names[:5],
                        "kind": r.kind,
                        "image": r.image,
                        "occupations": r.occupations,
                        "is_animation_studio": r.is_animation_studio,
                        "known_for": [w.target_title for w in r.works[:3]],
                        "sources": [
                            {
                                "provider": r.provider,
                                "provider_name": PROVIDER_NAMES[r.provider],
                                "ref": r.ref,
                                "url": r.url,
                            }
                        ],
                        "similarity": best_similarity(query, [r.name, *(r.alternative_names or [])]),
                    }
                )
        items.sort(key=lambda x: (-x["similarity"], x["sources"][0]["provider"] != "anilist"))
        return {
            "kind": filt,
            "results": items[:limit],
            "ambiguous": False,
            "ambiguity_note": (
                "People and studios with the same name are listed separately; providers do not share IDs for "
                "them, so check the 'known for' works."
                if filt != "character"
                else None
            ),
            "provider_status": [r[2] for r in results],
        }
