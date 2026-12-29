"""Map provider-specific formats and statuses onto our enums. Unknown inputs map to `unknown`, never a guess."""

from __future__ import annotations

from ..models.domain import ContentType, ReleaseStatus

C = ContentType

_ANILIST_FORMAT = {
    "TV": C.anime_tv,
    "TV_SHORT": C.tv_short,
    "MOVIE": C.anime_movie,
    "SPECIAL": C.special,
    "OVA": C.ova,
    "ONA": C.ona,
    "MUSIC": C.music,
    "NOVEL": C.novel,
    "ONE_SHOT": C.one_shot,
}
_JIKAN_TYPE = {
    "tv": C.anime_tv,
    "movie": C.anime_movie,
    "ova": C.ova,
    "special": C.special,
    "tv special": C.special,
    "ona": C.ona,
    "music": C.music,
    "manga": C.manga,
    "manhwa": C.manhwa,
    "manhua": C.manhua,
    "novel": C.novel,
    "light novel": C.light_novel,
    "one-shot": C.one_shot,
    "doujinshi": C.doujinshi,
    "oel": C.manga,
}
_KITSU_SUBTYPE = {
    "tv": C.anime_tv,
    "movie": C.anime_movie,
    "ova": C.ova,
    "ona": C.ona,
    "special": C.special,
    "music": C.music,
    "manga": C.manga,
    "manhwa": C.manhwa,
    "manhua": C.manhua,
    "novel": C.novel,
    "oneshot": C.one_shot,
    "doujin": C.doujinshi,
    "oel": C.manga,
}
_COUNTRY_COMIC = {"KR": C.manhwa, "CN": C.manhua, "TW": C.manhua, "HK": C.manhua}
_MANGADEX_LANG = {"ko": C.manhwa, "zh": C.manhua, "zh-hk": C.manhua, "ja": C.manga}
WEBTOON_TAGS = {"webtoon", "long strip"}


def anilist_content_type(fmt: str | None, country: str | None) -> ContentType:
    if fmt == "MANGA":
        return _COUNTRY_COMIC.get((country or "").upper(), C.manga)
    return _ANILIST_FORMAT.get(fmt or "", C.unknown)


def jikan_content_type(type_: str | None, media_type: str) -> ContentType:
    ct = _JIKAN_TYPE.get((type_ or "").strip().lower())
    if ct is None:
        return C.unknown
    return ct


def kitsu_content_type(subtype: str | None) -> ContentType:
    return _KITSU_SUBTYPE.get((subtype or "").strip().lower(), C.unknown)


def mangadex_content_type(original_language: str | None) -> ContentType:
    return _MANGADEX_LANG.get((original_language or "").lower(), C.manga if original_language else C.unknown)


def anilist_status(s: str | None) -> ReleaseStatus:
    return {
        "FINISHED": ReleaseStatus.completed,
        "RELEASING": ReleaseStatus.releasing,
        "NOT_YET_RELEASED": ReleaseStatus.announced,
        "CANCELLED": ReleaseStatus.cancelled,
        "HIATUS": ReleaseStatus.hiatus,
    }.get(s or "", ReleaseStatus.unknown)


def jikan_status(s: str | None) -> ReleaseStatus:
    return {
        "finished airing": ReleaseStatus.completed,
        "finished": ReleaseStatus.completed,
        "currently airing": ReleaseStatus.releasing,
        "publishing": ReleaseStatus.releasing,
        "not yet aired": ReleaseStatus.announced,
        "not yet published": ReleaseStatus.announced,
        "on hiatus": ReleaseStatus.hiatus,
        "discontinued": ReleaseStatus.cancelled,
    }.get((s or "").strip().lower(), ReleaseStatus.unknown)


def kitsu_status(s: str | None) -> ReleaseStatus:
    return {
        "finished": ReleaseStatus.completed,
        "current": ReleaseStatus.releasing,
        "upcoming": ReleaseStatus.announced,
        "unreleased": ReleaseStatus.announced,
        "tba": ReleaseStatus.announced,
    }.get((s or "").strip().lower(), ReleaseStatus.unknown)


def mangadex_status(s: str | None) -> ReleaseStatus:
    return {
        "ongoing": ReleaseStatus.releasing,
        "completed": ReleaseStatus.completed,
        "hiatus": ReleaseStatus.hiatus,
        "cancelled": ReleaseStatus.cancelled,
    }.get((s or "").strip().lower(), ReleaseStatus.unknown)


def matches_filter(
    content_type: ContentType, media_type: str, country: str | None, tag_names: list[str], filt: str
) -> bool:
    """Does a record match a UI filter chip? Heuristics are documented in API_SPEC.md."""
    tags = {t.lower() for t in tag_names}
    country = (country or "").upper()
    if filt in ("", "all"):
        return True
    if filt == "anime":
        return media_type == "anime"
    if filt == "manga":
        return content_type in (C.manga, C.one_shot) or (media_type == "manga" and content_type == C.unknown)
    if filt == "manhwa":
        return content_type == C.manhwa or (content_type == C.webtoon and country == "KR")
    if filt == "manhua":
        return content_type == C.manhua
    if filt == "webtoon":
        return content_type == C.webtoon or bool(tags & WEBTOON_TAGS)
    if filt == "light_novel":
        return content_type == C.light_novel or (content_type == C.novel and country == "JP")
    if filt == "web_novel":
        return content_type == C.web_novel or (content_type == C.novel and country in {"KR", "CN", "TW"})
    return False
