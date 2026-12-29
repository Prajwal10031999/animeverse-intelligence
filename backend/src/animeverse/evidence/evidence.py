"""Evidence items (what the report generator may cite) and the explainable confidence model."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel

from ..models.domain import SourceRecord
from ..resolution.reconcile import ReconciledField

PROVIDER_NAMES = {
    "anilist": "AniList",
    "jikan": "MyAnimeList (via Jikan)",
    "kitsu": "Kitsu",
    "mangadex": "MangaDex",
    "wikipedia": "Wikipedia",
}
# Wikipedia sections that narrate the story (full-spoiler material)
SPOILER_SECTIONS = re.compile(
    r"^(plot|synopsis|story|storyline|plot summary|summary|story arcs?|ending|"
    r"characters?|main characters|cast and characters|episodes?|chapters?|volumes?)$",
    re.I,
)
CONTEXT_SECTIONS = re.compile(
    r"^(production|development|background|conception|themes?|style|media|anime|"
    r"anime adaptation|adaptations?|television series|films?|reception|legacy|release|"
    r"publication|manga|novels?|webtoon|light novels?|other media)$",
    re.I,
)


class EvidenceItem(BaseModel):
    id: str
    provider: str
    provider_name: str
    kind: str  # synopsis | background | article_intro | article_section | metadata
    title: str
    url: str
    text: str
    retrieved_at: str
    spoiler_risk: str  # low | high
    section: str | None = None


class EvidenceSet:
    def __init__(self) -> None:
        self.items: list[EvidenceItem] = []

    def add(self, **kw: Any) -> EvidenceItem:
        item = EvidenceItem(
            id=f"E{len(self.items) + 1}", provider_name=PROVIDER_NAMES.get(kw["provider"], kw["provider"]), **kw
        )
        self.items.append(item)
        return item

    def by_id(self) -> dict[str, EvidenceItem]:
        return {i.id: i for i in self.items}


def collect_evidence(
    synopses: list[dict[str, Any]],
    backgrounds: list[dict[str, Any]],
    wiki_article: dict | None,
    *,
    spoiler_mode: str,
    depth: str,
    work_title: str,
) -> EvidenceSet:
    """Build the citable evidence set. `synopses`/`backgrounds`: dicts with provider, text, url, retrieved_at."""
    ev = EvidenceSet()
    for syn in synopses:
        if syn.get("text"):
            ev.add(
                provider=syn["provider"],
                kind="synopsis",
                title=f"{PROVIDER_NAMES[syn['provider']]} synopsis",
                url=syn["url"],
                text=syn["text"][:4000],
                retrieved_at=syn.get("retrieved_at", ""),
                spoiler_risk="low",
            )
    if depth == "deep":
        for bg in backgrounds:
            if bg.get("text"):
                ev.add(
                    provider=bg["provider"],
                    kind="background",
                    title=f"{PROVIDER_NAMES[bg['provider']]} background",
                    url=bg["url"],
                    text=bg["text"][:3000],
                    retrieved_at=bg.get("retrieved_at", ""),
                    spoiler_risk="low",
                )
    if wiki_article:
        url = wiki_article.get("url", "")
        retrieved = (wiki_article.get("source") or {}).get("retrieved_at", "")
        title = wiki_article.get("title", work_title)
        for sec in wiki_article.get("sections") or []:
            name, text = str(sec.get("title", "")), str(sec.get("text", "")).strip()
            if not text:
                continue
            anchor = url + ("#" + name.replace(" ", "_") if name != "Introduction" else "")
            if name == "Introduction":
                ev.add(
                    provider="wikipedia",
                    kind="article_intro",
                    title=f"Wikipedia: {title}",
                    url=url,
                    text=text[:3500],
                    retrieved_at=retrieved,
                    spoiler_risk="low",
                    section=name,
                )
            elif SPOILER_SECTIONS.match(name):
                if spoiler_mode == "full":
                    limit = 9000 if depth == "deep" else 3500
                    ev.add(
                        provider="wikipedia",
                        kind="article_section",
                        title=f"Wikipedia: {title} — {name}",
                        url=anchor,
                        text=text[:limit],
                        retrieved_at=retrieved,
                        spoiler_risk="high",
                        section=name,
                    )
            elif depth == "deep" and CONTEXT_SECTIONS.match(name):
                ev.add(
                    provider="wikipedia",
                    kind="article_section",
                    title=f"Wikipedia: {title} — {name}",
                    url=anchor,
                    text=text[:2500],
                    retrieved_at=retrieved,
                    spoiler_risk="low",
                    section=name,
                )
    return ev


def confidence(
    records: list[SourceRecord], fields: dict[str, ReconciledField], wiki_confidence: str | None
) -> dict[str, Any]:
    """Qualitative, explainable confidence — no invented probabilities."""
    providers = sorted({r.provider for r in records})
    core = ["content_type", "status", "start_date"]
    core_present = [f for f in core if fields.get(f) and fields[f].value is not None]
    conflicts = [f for f, v in fields.items() if v.conflict]
    reasons = [
        f"{len(providers)} structured source(s) linked by provider IDs: "
        f"{', '.join(PROVIDER_NAMES[p] for p in providers) or 'none'}"
    ]
    reasons.append(f"{len(core_present)}/{len(core)} core fields available")
    if conflicts:
        reasons.append(f"conflicting fields: {', '.join(conflicts)}")
    if wiki_confidence:
        reasons.append(f"Wikipedia article matched with {wiki_confidence} confidence")
    if len(providers) >= 2 and len(core_present) == len(core) and not set(conflicts) & set(core):
        level = "strong"
    elif providers and core_present:
        level = "moderate"
    else:
        level = "limited"
    return {"level": level, "reasons": reasons, "conflicts": conflicts}
