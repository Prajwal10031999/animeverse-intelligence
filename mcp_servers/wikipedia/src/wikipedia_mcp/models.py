"""Structured outputs returned by the MCP tools."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SourceInfo(BaseModel):
    provider: str = "wikipedia"
    api: str = Field(description="MediaWiki Action API endpoint that was queried")
    language: str
    retrieved_at: str = Field(description="UTC ISO-8601 timestamp of retrieval")
    license: str = "CC BY-SA 4.0 (text); attribute and link to the article"
    cached: bool = False


class SearchHit(BaseModel):
    title: str
    pageid: int | None = None
    extract: str | None = Field(default=None, description="Short plain-text intro extract, if available")
    url: str
    is_disambiguation: bool = False
    rank: int


class SearchResult(BaseModel):
    query: str
    hits: list[SearchHit]
    source: SourceInfo


class ArticleSection(BaseModel):
    title: str
    level: int
    text: str


class RevisionInfo(BaseModel):
    revid: int | None = None
    timestamp: str | None = None


class Article(BaseModel):
    title: str
    pageid: int
    url: str
    extract: str = Field(description="Plain-text article content (possibly truncated)")
    truncated: bool
    total_chars: int
    sections: list[ArticleSection]
    is_disambiguation: bool = False
    redirected_from: str | None = None
    revision: RevisionInfo
    last_touched: str | None = None
    source: SourceInfo


class RelatedPage(BaseModel):
    title: str
    pageid: int | None = None
    extract: str | None = None
    url: str
    relationship: str = Field(
        default="outgoing_link",
        description="How the page is related. 'outgoing_link' only means the source article links to it; "
        "it does not imply any semantic relationship.",
    )


class RelatedPages(BaseModel):
    title: str
    pageid: int
    pages: list[RelatedPage]
    source: SourceInfo


class LanguageLink(BaseModel):
    language: str
    title: str
    url: str | None = None


class PageMetadata(BaseModel):
    title: str
    pageid: int
    url: str
    length: int | None = None
    last_touched: str | None = None
    revision: RevisionInfo
    categories: list[str]
    language_links: list[LanguageLink]
    is_disambiguation: bool = False
    source: SourceInfo
