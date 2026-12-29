"""Provider-independent domain models. Every value carries its provider so provenance is never lost."""

from __future__ import annotations

import re
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator

PROVIDERS = ("anilist", "jikan", "kitsu", "mangadex", "wikipedia")
_REF_RE = re.compile(
    r"^(anilist|jikan|kitsu|mangadex|wikipedia):(anime|manga|person|studio|character|page):([A-Za-z0-9\-]{1,64})$"
)


class MediaType(StrEnum):
    anime = "anime"
    manga = "manga"


class ContentType(StrEnum):
    """What the user sees as the 'kind' of work."""

    anime_tv = "anime_tv"
    anime_movie = "anime_movie"
    ova = "ova"
    ona = "ona"
    special = "special"
    tv_short = "tv_short"
    music = "music"
    manga = "manga"
    manhwa = "manhwa"
    manhua = "manhua"
    webtoon = "webtoon"
    light_novel = "light_novel"
    web_novel = "web_novel"
    novel = "novel"
    one_shot = "one_shot"
    doujinshi = "doujinshi"
    unknown = "unknown"


ANIME_TYPES = {
    ContentType.anime_tv,
    ContentType.anime_movie,
    ContentType.ova,
    ContentType.ona,
    ContentType.special,
    ContentType.tv_short,
    ContentType.music,
}

CONTENT_LABELS = {
    ContentType.anime_tv: "Anime (TV)",
    ContentType.anime_movie: "Anime film",
    ContentType.ova: "OVA",
    ContentType.ona: "ONA",
    ContentType.special: "Special",
    ContentType.tv_short: "TV short",
    ContentType.music: "Music video",
    ContentType.manga: "Manga",
    ContentType.manhwa: "Manhwa",
    ContentType.manhua: "Manhua",
    ContentType.webtoon: "Webtoon",
    ContentType.light_novel: "Light novel",
    ContentType.web_novel: "Web novel",
    ContentType.novel: "Novel",
    ContentType.one_shot: "One-shot",
    ContentType.doujinshi: "Doujinshi",
    ContentType.unknown: "Unknown type",
}


class ReleaseStatus(StrEnum):
    announced = "announced"
    releasing = "releasing"
    completed = "completed"
    hiatus = "hiatus"
    cancelled = "cancelled"
    unknown = "unknown"


class FuzzyDate(BaseModel):
    year: int | None = None
    month: int | None = None
    day: int | None = None

    @field_validator("year")
    @classmethod
    def _year(cls, v: int | None) -> int | None:
        return v if v is None or 1800 <= v <= 2200 else None

    @field_validator("month")
    @classmethod
    def _month(cls, v: int | None) -> int | None:
        return v if v is None or 1 <= v <= 12 else None

    @field_validator("day")
    @classmethod
    def _day(cls, v: int | None) -> int | None:
        return v if v is None or 1 <= v <= 31 else None

    def is_empty(self) -> bool:
        return self.year is None

    def iso(self) -> str | None:
        if self.year is None:
            return None
        if self.month is None:
            return f"{self.year:04d}"
        if self.day is None:
            return f"{self.year:04d}-{self.month:02d}"
        return f"{self.year:04d}-{self.month:02d}-{self.day:02d}"


class Titles(BaseModel):
    preferred: str
    romaji: str | None = None
    english: str | None = None
    native: str | None = None
    synonyms: list[str] = Field(default_factory=list)

    def all(self) -> list[str]:
        seen: list[str] = []
        for t in [self.preferred, self.english, self.romaji, self.native, *self.synonyms]:
            if t and t not in seen:
                seen.append(t)
        return seen


class PersonCredit(BaseModel):
    ref: str | None = None
    name: str
    native_name: str | None = None
    role: str
    url: str | None = None
    provider: str


class OrgCredit(BaseModel):
    ref: str | None = None
    name: str
    role: str  # animation_studio | studio | producer | licensor | serialization | publisher
    is_main: bool = False
    url: str | None = None
    provider: str


class RelationEdge(BaseModel):
    relation: str  # ADAPTATION, SOURCE, SEQUEL, PREQUEL, SIDE_STORY, SPIN_OFF, ALTERNATIVE, PARENT, ...
    target_ref: str | None = None
    target_title: str
    target_media_type: str | None = None
    target_format: str | None = None
    target_year: int | None = None
    target_status: str | None = None
    target_cover: str | None = None
    target_mal_id: str | None = None  # provider-declared MyAnimeList id of the target, used for de-duplication
    url: str | None = None
    provider: str


class CharacterRef(BaseModel):
    ref: str | None = None
    name: str
    native_name: str | None = None
    role: str | None = None
    image: str | None = None
    url: str | None = None
    voice_actors: list[PersonCredit] = Field(default_factory=list)
    provider: str


class Score(BaseModel):
    label: str
    value: float
    scale: float
    votes: int | None = None
    provider: str


class Tag(BaseModel):
    name: str
    rank: int | None = None
    is_spoiler: bool = False


class CrossIds(BaseModel):
    anilist: str | None = None
    mal: str | None = None
    kitsu: str | None = None
    mangadex: str | None = None


class SourceRecord(BaseModel):
    """One provider's normalised view of one work."""

    provider: str
    provider_id: str
    media_type: MediaType
    ref: str
    url: str
    titles: Titles
    content_type: ContentType = ContentType.unknown
    format_raw: str | None = None
    country: str | None = None
    original_language: str | None = None
    status: ReleaseStatus = ReleaseStatus.unknown
    status_raw: str | None = None
    start_date: FuzzyDate = Field(default_factory=FuzzyDate)
    end_date: FuzzyDate = Field(default_factory=FuzzyDate)
    season: str | None = None
    episodes: int | None = None
    episode_minutes: int | None = None
    chapters: int | None = None
    volumes: int | None = None
    source_material: str | None = None
    synopsis: str | None = None
    background: str | None = None
    genres: list[str] = Field(default_factory=list)
    tags: list[Tag] = Field(default_factory=list)
    demographic: str | None = None
    cover_url: str | None = None
    banner_url: str | None = None
    is_adult: bool = False
    staff: list[PersonCredit] = Field(default_factory=list)
    organizations: list[OrgCredit] = Field(default_factory=list)
    relations: list[RelationEdge] = Field(default_factory=list)
    characters: list[CharacterRef] = Field(default_factory=list)
    scores: list[Score] = Field(default_factory=list)
    cross_ids: CrossIds = Field(default_factory=CrossIds)
    external_links: list[dict[str, str]] = Field(default_factory=list)
    next_episode: dict | None = None
    retrieved_at: str
    detail_level: str = "search"  # "search" (partial) or "full"
    raw: dict | None = Field(default=None, exclude=True, repr=False)  # original payload, stored separately


class EntitySummaryRecord(BaseModel):
    """Person, studio or character as seen by one provider."""

    provider: str
    provider_id: str
    kind: str  # person | studio | character
    ref: str
    url: str
    name: str
    native_name: str | None = None
    alternative_names: list[str] = Field(default_factory=list)
    description: str | None = None
    image: str | None = None
    occupations: list[str] = Field(default_factory=list)
    birth_date: FuzzyDate = Field(default_factory=FuzzyDate)
    home_town: str | None = None
    is_animation_studio: bool | None = None
    works: list[RelationEdge] = Field(default_factory=list)  # relation = role/position
    voice_roles: list[RelationEdge] = Field(default_factory=list)
    retrieved_at: str


def make_ref(provider: str, kind: str, provider_id: str | int) -> str:
    return f"{provider}:{kind}:{provider_id}"


def parse_ref(ref: str) -> tuple[str, str, str]:
    m = _REF_RE.match(ref or "")
    if not m:
        raise ValueError("Invalid reference. Expected 'provider:kind:id', e.g. 'anilist:manga:30002'.")
    return m.group(1), m.group(2), m.group(3)
