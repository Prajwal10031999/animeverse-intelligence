"""Common adapter interface and helpers."""

from __future__ import annotations

import html
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from ..http import SafeHttpClient
from ..models.domain import EntitySummaryRecord, SourceRecord

IMAGE_HOSTS = frozenset(
    {
        "s4.anilist.co",
        "img.anili.st",
        "cdn.myanimelist.net",
        "media.kitsu.io",
        "media.kitsu.app",
        "upload.wikimedia.org",
    }
)
_TAG_RE = re.compile(r"<[^>]+>")
_BR_RE = re.compile(r"<br\s*/?>", re.I)
_SPOILER_RE = re.compile(r"~!.*?!~", re.S)  # AniList spoiler markup
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")


def clean_text(value: Any, *, strip_spoiler_markup: bool = True, max_len: int = 20_000) -> str | None:
    """Turn provider text (may contain HTML/markdown) into safe plain text."""
    if not isinstance(value, str):
        return None
    text = _BR_RE.sub("\n", value)
    text = _TAG_RE.sub("", text)
    text = html.unescape(text)
    if strip_spoiler_markup:
        text = _SPOILER_RE.sub("[spoiler removed]", text)
    text = _MD_LINK_RE.sub(r"\1", text)
    text = text.replace("__", "").replace("\r", "")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:max_len] or None


def safe_image(url: Any) -> str | None:
    if not isinstance(url, str) or not url.startswith("https://"):
        return None
    host = url[8:].split("/", 1)[0].lower()
    return url if host in IMAGE_HOSTS else None


def as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


@dataclass
class Capabilities:
    media_types: tuple[str, ...] = ("anime", "manga")
    people: bool = False
    studios: bool = False
    characters: bool = False
    relations: bool = False
    cross_ids: bool = False


@dataclass
class SourceInfo:
    id: str
    name: str
    kind: str  # graphql | rest | json_api | mcp | extension
    base_url: str
    auth: str
    capabilities: Capabilities
    rate_limit: str
    attribution: str
    policy_url: str
    notes: list[str] = field(default_factory=list)
    official: bool = True


class SourceAdapter(ABC):
    info: SourceInfo

    def __init__(self, http: SafeHttpClient):
        self.http = http

    @property
    def id(self) -> str:
        return self.info.id

    @abstractmethod
    async def search(self, query: str, media_type: str | None, limit: int) -> list[SourceRecord]:
        """Search works. media_type None = both anime and manga."""

    @abstractmethod
    async def get_entity(self, kind: str, provider_id: str) -> SourceRecord:
        """Full record for one work."""

    async def get_related_entities(self, kind: str, provider_id: str) -> SourceRecord:
        """Default: relations are part of the full record."""
        return await self.get_entity(kind, provider_id)

    async def search_people(self, query: str, limit: int) -> list[EntitySummaryRecord]:
        return []

    async def search_studios(self, query: str, limit: int) -> list[EntitySummaryRecord]:
        return []

    async def search_characters(self, query: str, limit: int) -> list[EntitySummaryRecord]:
        return []

    async def get_person(self, provider_id: str) -> EntitySummaryRecord:
        raise NotImplementedError

    async def get_studio(self, provider_id: str) -> EntitySummaryRecord:
        raise NotImplementedError

    async def get_character(self, provider_id: str) -> EntitySummaryRecord:
        raise NotImplementedError

    @abstractmethod
    async def health_check(self) -> None:
        """Make one cheap live request. Raise SourceError on failure."""
