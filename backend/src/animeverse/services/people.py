"""Person, studio and character pages."""

from __future__ import annotations

from typing import Any

from ..db import utc_now
from ..evidence.evidence import PROVIDER_NAMES
from ..http import SourceError
from ..models.domain import parse_ref
from ..sources.registry import SourceRegistry
from .entities import EntityNotFound, ProviderDisabled


class PeopleService:
    def __init__(self, registry: SourceRegistry):
        self.registry = registry

    async def get(self, ref: str) -> dict[str, Any]:
        provider, kind, pid = parse_ref(ref)
        if kind not in ("person", "studio", "character") or provider not in self.registry.adapters:
            raise EntityNotFound("Not a person/studio/character reference")
        if not self.registry.is_enabled(provider):
            raise ProviderDisabled(f"{PROVIDER_NAMES.get(provider, provider)} is disabled")
        adapter = self.registry.adapters[provider]
        caps = adapter.info.capabilities
        if not pid.isdigit() or not {"person": caps.people, "studio": caps.studios, "character": caps.characters}[kind]:
            raise EntityNotFound("Unsupported reference")
        try:
            rec = await {
                "person": adapter.get_person,
                "studio": adapter.get_studio,
                "character": adapter.get_character,
            }[kind](pid)
        except SourceError as exc:
            if exc.kind == "not_found":
                raise EntityNotFound(exc.message) from None
            raise
        statuses = [{"provider": provider, "status": "ok", "role": "primary"}]
        wiki = None
        if kind in ("person", "studio") and self.registry.is_enabled("wikipedia"):
            known = [w.target_title for w in rec.works]
            try:
                m = await self.registry.wikipedia.match_person(rec.name, known)
                statuses.append({"provider": "wikipedia", "status": "ok" if m else "no_match"})
                if m:
                    wiki = {
                        "title": m.title,
                        "url": m.url,
                        "extract": m.extract,
                        "confidence": m.confidence,
                        "match_reason": m.reason,
                        "retrieved_at": m.retrieved_at,
                        "license": "CC BY-SA 4.0",
                    }
            except SourceError as exc:
                statuses.append({"provider": "wikipedia", "status": "error", "error": exc.public()})
        data = rec.model_dump()
        data.update(
            {
                "provider_name": PROVIDER_NAMES[provider],
                "wikipedia": wiki,
                "provider_status": statuses,
                "generated_at": utc_now(),
                "description_note": (
                    "Character descriptions may contain spoilers; text marked as spoiler by "
                    "the source has been removed."
                    if kind == "character"
                    else None
                ),
            }
        )
        return data
