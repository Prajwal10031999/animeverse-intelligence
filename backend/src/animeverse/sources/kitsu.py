"""Kitsu JSON:API adapter (https://hummingbird-me.github.io/api-docs/). Public reads need no auth."""

from __future__ import annotations

import os
from typing import Any

from ..db import utc_now
from ..http import SourceError
from ..models.domain import CrossIds, FuzzyDate, MediaType, Score, SourceRecord, Titles, make_ref
from ..resolution.classify import kitsu_content_type, kitsu_status
from .base import Capabilities, SourceAdapter, SourceInfo, as_int, clean_text, safe_image

BASE = os.environ.get("KITSU_BASE_URL", "https://kitsu.io/api/edge").rstrip("/")
if not BASE.startswith(("https://kitsu.io/", "https://kitsu.app/")):
    BASE = "https://kitsu.io/api/edge"


def _iso_date(value: Any) -> FuzzyDate:
    if isinstance(value, str) and len(value) >= 4 and value[:4].isdigit():
        parts = value.split("-")
        return FuzzyDate(
            year=int(parts[0]),
            month=as_int(parts[1]) if len(parts) > 1 else None,
            day=as_int(parts[2][:2]) if len(parts) > 2 else None,
        )
    return FuzzyDate()


class KitsuAdapter(SourceAdapter):
    info = SourceInfo(
        id="kitsu",
        name="Kitsu",
        kind="json_api",
        base_url=BASE,
        auth="none for public GET endpoints",
        capabilities=Capabilities(cross_ids=True),
        rate_limit="Not documented; client limited to 2 requests/s; page[limit] max 20",
        attribution="Data from Kitsu (kitsu.app).",
        policy_url="https://kitsu.io/terms",
        notes=[
            "Kitsu terms page is JavaScript-rendered and could not be reviewed automatically.",
            "Relationships (staff, productions, mediaRelationships) are not requested in v1.",
        ],
    )

    def _mappings(self, item: dict, included: list) -> CrossIds:
        ids = {
            (m.get("id"))
            for m in (((item.get("relationships") or {}).get("mappings") or {}).get("data") or [])
            if isinstance(m, dict)
        }
        cross = CrossIds(kitsu=str(item.get("id")))
        for inc in included or []:
            if not isinstance(inc, dict) or inc.get("type") != "mappings" or inc.get("id") not in ids:
                continue
            a = inc.get("attributes") or {}
            site, ext = str(a.get("externalSite", "")), str(a.get("externalId", "")).strip()
            if not ext.isdigit():
                continue
            if site.startswith("myanimelist/"):
                cross.mal = ext
            elif site.startswith("anilist/"):
                cross.anilist = ext
        return cross

    def parse_item(self, item: dict, included: list, kind: str, detail: str, retrieved_at: str) -> SourceRecord:
        if not isinstance(item, dict) or not str(item.get("id", "")).isdigit():
            raise SourceError("kitsu", "bad_response", "record without id")
        a = item.get("attributes") or {}
        titles = a.get("titles") or {}
        english = titles.get("en") or titles.get("en_us")
        romaji = titles.get("en_jp") or titles.get("en_kr") or titles.get("en_cn")
        native = titles.get("ja_jp") or titles.get("ko_kr") or titles.get("zh_cn")
        preferred = english or a.get("canonicalTitle") or romaji or "Untitled"
        scores = []
        try:
            if a.get("averageRating") is not None:
                scores.append(
                    Score(
                        label="Kitsu average rating",
                        value=float(a["averageRating"]),
                        scale=100,
                        votes=as_int(a.get("userCount")),
                        provider="kitsu",
                    )
                )
        except (TypeError, ValueError):
            pass
        slug = a.get("slug")
        subtype = a.get("subtype") or a.get("showType") or a.get("mangaType")
        ct = kitsu_content_type(subtype)
        return SourceRecord(
            provider="kitsu",
            provider_id=str(item["id"]),
            media_type=MediaType(kind),
            ref=make_ref("kitsu", kind, item["id"]),
            url=f"https://kitsu.app/{kind}/{slug or item['id']}",
            titles=Titles(
                preferred=preferred,
                romaji=romaji,
                english=english,
                native=native,
                synonyms=[t for t in (a.get("abbreviatedTitles") or []) if isinstance(t, str)],
            ),
            content_type=ct,
            format_raw=subtype,
            country={"manhwa": "KR", "manhua": "CN"}.get(ct.value),
            status=kitsu_status(a.get("status")),
            status_raw=a.get("status"),
            start_date=_iso_date(a.get("startDate")),
            end_date=_iso_date(a.get("endDate")),
            episodes=as_int(a.get("episodeCount")),
            episode_minutes=as_int(a.get("episodeLength")),
            chapters=as_int(a.get("chapterCount")),
            volumes=as_int(a.get("volumeCount")),
            synopsis=clean_text(a.get("synopsis") or a.get("description")),
            cover_url=safe_image(
                (a.get("posterImage") or {}).get("large") or (a.get("posterImage") or {}).get("medium")
            ),
            is_adult=bool(a.get("nsfw")),
            scores=scores,
            cross_ids=self._mappings(item, included),
            retrieved_at=retrieved_at,
            detail_level=detail,
        )

    async def search(self, query: str, media_type: str | None, limit: int) -> list[SourceRecord]:
        kinds = [media_type] if media_type in ("anime", "manga") else ["anime", "manga"]
        out: list[SourceRecord] = []
        now = utc_now()
        for kind in kinds:
            res = await self.http.request_json(
                "kitsu",
                "GET",
                f"{BASE}/{kind}",
                params={"filter[text]": query, "page[limit]": str(max(1, min(limit, 20))), "include": "mappings"},
            )
            body = res.data if isinstance(res.data, dict) else {}
            for item in body.get("data") or []:
                try:
                    rec = self.parse_item(item, body.get("included") or [], kind, "search", now)
                except SourceError:
                    continue
                if not rec.is_adult:
                    out.append(rec)
        return out

    async def get_entity(self, kind: str, provider_id: str) -> SourceRecord:
        if kind not in ("anime", "manga") or not provider_id.isdigit():
            raise SourceError("kitsu", "not_found", "invalid Kitsu id", 404)
        res = await self.http.request_json(
            "kitsu", "GET", f"{BASE}/{kind}/{provider_id}", params={"include": "mappings"}
        )
        body = res.data if isinstance(res.data, dict) else {}
        if not isinstance(body.get("data"), dict):
            raise SourceError("kitsu", "not_found", "record not found", 404)
        rec = self.parse_item(body["data"], body.get("included") or [], kind, "full", utc_now())
        rec.raw = body["data"]
        return rec

    async def find_by_mal(self, kind: str, mal_id: str) -> SourceRecord | None:
        """Kitsu lookup through its `mappings` resource (externalSite myanimelist/<kind>)."""
        if kind not in ("anime", "manga") or not mal_id.isdigit():
            return None
        res = await self.http.request_json(
            "kitsu",
            "GET",
            f"{BASE}/mappings",
            params={"filter[externalSite]": f"myanimelist/{kind}", "filter[externalId]": mal_id, "include": "item"},
        )
        body = res.data if isinstance(res.data, dict) else {}
        for inc in body.get("included") or []:
            if isinstance(inc, dict) and inc.get("type") == kind:
                rec = self.parse_item(inc, [], kind, "search", utc_now())
                rec.cross_ids.mal = mal_id  # established by the mapping we queried
                return rec
        return None

    async def health_check(self) -> None:
        res = await self.http.request_json("kitsu", "GET", f"{BASE}/anime/1", use_cache=False)
        if not isinstance(res.data, dict) or "data" not in res.data:
            raise SourceError("kitsu", "bad_response", "unexpected health response")
