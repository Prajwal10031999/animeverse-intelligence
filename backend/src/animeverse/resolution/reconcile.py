"""Field-level reconciliation with a documented, field-specific source-priority policy.

* Every observation is preserved (value, original value, provider, URL, timestamp).
* The selected value comes from the highest-priority provider that has a non-null value.
* Disagreements are flagged as conflicts and surfaced — never averaged or silently resolved.
* Missing values stay missing.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from ..models.domain import CONTENT_LABELS, ContentType, ReleaseStatus, SourceRecord
from .normalize import normalize_title

DEFAULT_PRIORITY = ("anilist", "jikan", "kitsu", "mangadex")
FIELD_PRIORITY: dict[str, tuple[str, ...]] = {
    "native_title": ("anilist", "mangadex", "jikan", "kitsu"),
    "romaji_title": ("anilist", "jikan", "kitsu", "mangadex"),
    "english_title": ("anilist", "jikan", "kitsu", "mangadex"),
    "content_type": ("anilist", "jikan", "kitsu", "mangadex"),
}
RECONCILED_FIELDS = (
    "english_title",
    "romaji_title",
    "native_title",
    "content_type",
    "format",
    "country",
    "status",
    "start_date",
    "end_date",
    "season",
    "episodes",
    "episode_minutes",
    "chapters",
    "volumes",
    "source_material",
    "demographic",
)
# Fields where disagreement is expected and not meaningful as a conflict
_NO_CONFLICT = {"format", "source_material", "demographic", "season", "episode_minutes"}


class Observation(BaseModel):
    provider: str
    source_ref: str
    source_url: str
    value: Any
    original: Any
    display: str | None
    retrieved_at: str
    status: str  # selected | agrees | conflicts | ignored_null


class ReconciledField(BaseModel):
    field: str
    value: Any = None
    display: str | None = None
    provider: str | None = None
    source_url: str | None = None
    source_ref: str | None = None
    retrieved_at: str | None = None
    conflict: bool = False
    note: str | None = None
    observations: list[Observation]


def _extract(rec: SourceRecord, field: str) -> tuple[Any, Any, str | None]:
    """Return (normalised comparable value, original value, display string)."""
    t = rec.titles
    if field == "english_title":
        return (normalize_title(t.english) if t.english else None), t.english, t.english
    if field == "romaji_title":
        return (normalize_title(t.romaji) if t.romaji else None), t.romaji, t.romaji
    if field == "native_title":
        return (t.native.strip() if t.native else None), t.native, t.native
    if field == "content_type":
        ct = rec.content_type
        return (
            (None if ct == ContentType.unknown else ct.value),
            rec.format_raw,
            (None if ct == ContentType.unknown else CONTENT_LABELS[ct]),
        )
    if field == "format":
        return rec.format_raw, rec.format_raw, rec.format_raw
    if field == "country":
        return rec.country, rec.country, rec.country
    if field == "status":
        s = rec.status
        return (
            (None if s == ReleaseStatus.unknown else s.value),
            rec.status_raw,
            (None if s == ReleaseStatus.unknown else s.value.replace("_", " ").capitalize()),
        )
    if field in ("start_date", "end_date"):
        d = getattr(rec, field)
        return d.iso(), d.model_dump(), d.iso()
    value = getattr(rec, field, None)
    return value, value, (str(value) if value is not None else None)


def _compatible(field: str, a: Any, b: Any) -> bool:
    if a == b:
        return True
    if field in ("start_date", "end_date") and isinstance(a, str) and isinstance(b, str):
        # "2016" is compatible with "2016-07-01": less precise, not contradictory
        return a.startswith(b) or b.startswith(a)
    if field == "content_type" and {a, b} <= {"novel", "light_novel", "web_novel"}:
        return True
    return False


def reconcile_field(field: str, records: list[SourceRecord]) -> ReconciledField:
    priority = FIELD_PRIORITY.get(field, DEFAULT_PRIORITY)
    ordered = sorted(records, key=lambda r: priority.index(r.provider) if r.provider in priority else 99)
    observations: list[Observation] = []
    selected: Observation | None = None
    for rec in ordered:
        norm, original, display = _extract(rec, field)
        obs = Observation(
            provider=rec.provider,
            source_ref=rec.ref,
            source_url=rec.url,
            value=norm,
            original=original,
            display=display,
            retrieved_at=rec.retrieved_at,
            status="ignored_null",
        )
        if norm is not None:
            if selected is None:
                obs.status = "selected"
                selected = obs
            elif _compatible(field, selected.value, norm):
                obs.status = "agrees"
            else:
                obs.status = "conflicts"
        observations.append(obs)
    conflict = field not in _NO_CONFLICT and any(o.status == "conflicts" for o in observations)
    note = None
    if conflict:
        others = ", ".join(f"{o.provider}: {o.display}" for o in observations if o.status == "conflicts")
        note = f"Sources disagree. Showing {selected.provider} (field priority policy); also reported — {others}."
    if (
        field in ("episodes", "chapters", "volumes")
        and selected is None
        and any(r.status == ReleaseStatus.releasing for r in records)
    ):
        note = "Not available — the work is still releasing, so sources do not report a final count."
    return ReconciledField(
        field=field,
        value=selected.value if selected else None,
        display=selected.display if selected else None,
        provider=selected.provider if selected else None,
        source_url=selected.source_url if selected else None,
        source_ref=selected.source_ref if selected else None,
        retrieved_at=selected.retrieved_at if selected else None,
        conflict=conflict,
        note=note,
        observations=observations,
    )


def reconcile(records: list[SourceRecord]) -> dict[str, ReconciledField]:
    return {f: reconcile_field(f, records) for f in RECONCILED_FIELDS}
