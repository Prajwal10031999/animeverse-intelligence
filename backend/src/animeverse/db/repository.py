"""Persistence for entities, evidence and raw payloads."""

from __future__ import annotations

import hashlib
import json
import secrets
from typing import Any

from ..models.domain import SourceRecord
from ..resolution.normalize import normalize_title
from ..resolution.reconcile import ReconciledField
from .database import Database, utc_now

MAX_RAW_BYTES = 512_000


class EntityRepository:
    def __init__(self, db: Database):
        self.db = db

    def find_entity_by_refs(self, refs: list[str]) -> str | None:
        if not refs:
            return None
        marks = ",".join("?" for _ in refs)
        row = self.db.one(f"SELECT entity_id FROM entity_sources WHERE ref IN ({marks}) LIMIT 1", tuple(refs))  # noqa: S608
        return row["entity_id"] if row else None

    def refs_for_entity(self, entity_id: str) -> list[dict[str, Any]]:
        return [dict(r) for r in self.db.query("SELECT * FROM entity_sources WHERE entity_id = ?", (entity_id,))]

    def save_work(
        self,
        primary: SourceRecord,
        records: list[SourceRecord],
        fields: dict[str, ReconciledField],
        wiki: dict[str, Any] | None,
        preferred_title: str,
        content_type: str,
    ) -> str:
        now = utc_now()
        refs = [r.ref for r in records] + ([wiki["ref"]] if wiki else [])
        with self.db.tx() as c:
            entity_id = self.find_entity_by_refs(refs) or f"e_{secrets.token_hex(8)}"
            c.execute(
                "INSERT INTO entities(id, kind, media_type, preferred_title, content_type, primary_ref, created_at, "
                "updated_at) VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET preferred_title=excluded."
                "preferred_title, content_type=excluded.content_type, updated_at=excluded.updated_at",
                (entity_id, "work", primary.media_type.value, preferred_title, content_type, primary.ref, now, now),
            )
            for rec in records:
                method = "primary" if rec.ref == primary.ref else "cross_id"
                c.execute(
                    "INSERT INTO entity_sources(ref, entity_id, provider, provider_id, link_method, confidence, "
                    "created_at) VALUES (?,?,?,?,?,?,?) ON CONFLICT(ref) DO UPDATE SET entity_id=excluded."
                    "entity_id",
                    (rec.ref, entity_id, rec.provider, rec.provider_id, method, "high", now),
                )
                raw_id = None
                if rec.raw is not None:
                    payload = json.dumps(rec.raw, ensure_ascii=False, sort_keys=True)
                    if len(payload.encode()) <= MAX_RAW_BYTES:
                        digest = hashlib.sha256(payload.encode()).hexdigest()
                        c.execute(
                            "INSERT OR IGNORE INTO raw_payloads(provider, ref, sha256, size_bytes, payload, "
                            "retrieved_at) VALUES (?,?,?,?,?,?)",
                            (rec.provider, rec.ref, digest, len(payload.encode()), payload, rec.retrieved_at),
                        )
                        row = c.execute(
                            "SELECT id FROM raw_payloads WHERE ref=? AND sha256=?", (rec.ref, digest)
                        ).fetchone()
                        raw_id = row[0] if row else None
                        # retention: keep the 3 most recent payload versions per ref
                        c.execute(
                            "DELETE FROM raw_payloads WHERE ref = ? AND id NOT IN (SELECT id FROM raw_payloads "
                            "WHERE ref = ? ORDER BY id DESC LIMIT 3)",
                            (rec.ref, rec.ref),
                        )
                c.execute(
                    "INSERT OR REPLACE INTO source_records(ref, entity_id, provider, kind, detail_level, "
                    "record_json, raw_payload_id, retrieved_at) VALUES (?,?,?,?,?,?,?,?)",
                    (
                        rec.ref,
                        entity_id,
                        rec.provider,
                        rec.media_type.value,
                        rec.detail_level,
                        rec.model_dump_json(),
                        raw_id,
                        rec.retrieved_at,
                    ),
                )
                for title in rec.titles.all():
                    c.execute(
                        "INSERT OR IGNORE INTO alt_titles(entity_id, title, normalized, language, provider) "
                        "VALUES (?,?,?,?,?)",
                        (entity_id, title, normalize_title(title), None, rec.provider),
                    )
                for p in rec.staff:
                    if p.ref:
                        c.execute(
                            "INSERT OR REPLACE INTO people(ref, name, native_name, provider, url, updated_at) "
                            "VALUES (?,?,?,?,?,?)",
                            (p.ref, p.name, p.native_name, p.provider, p.url, now),
                        )
                        c.execute(
                            "INSERT OR IGNORE INTO credits(entity_id, target_ref, target_kind, role, provider) "
                            "VALUES (?,?,?,?,?)",
                            (entity_id, p.ref, "person", p.role, p.provider),
                        )
                for o in rec.organizations:
                    if o.ref:
                        c.execute(
                            "INSERT OR REPLACE INTO organizations(ref, name, provider, url, updated_at) "
                            "VALUES (?,?,?,?,?)",
                            (o.ref, o.name, o.provider, o.url, now),
                        )
                        c.execute(
                            "INSERT OR IGNORE INTO credits(entity_id, target_ref, target_kind, role, provider) "
                            "VALUES (?,?,?,?,?)",
                            (entity_id, o.ref, "organization", o.role, o.provider),
                        )
                for rel in rec.relations:
                    if rel.target_ref:
                        c.execute(
                            "INSERT OR IGNORE INTO entity_relations(from_entity_id, to_ref, relation, to_title, "
                            "to_media_type, to_format, provider) VALUES (?,?,?,?,?,?,?)",
                            (
                                entity_id,
                                rel.target_ref,
                                rel.relation,
                                rel.target_title,
                                rel.target_media_type,
                                rel.target_format,
                                rel.provider,
                            ),
                        )
            if wiki:
                c.execute(
                    "INSERT INTO entity_sources(ref, entity_id, provider, provider_id, link_method, confidence, "
                    "created_at) VALUES (?,?,?,?,?,?,?) ON CONFLICT(ref) DO UPDATE SET entity_id=excluded."
                    "entity_id, confidence=excluded.confidence",
                    (wiki["ref"], entity_id, "wikipedia", str(wiki["pageid"]), "title_match", wiki["confidence"], now),
                )
            for f in fields.values():
                for o in f.observations:
                    c.execute(
                        "INSERT INTO field_observations(entity_id, field, normalized_value, original_value, provider, "
                        "source_ref, source_url, retrieved_at, source_updated_at, extraction_method, status, "
                        "conflict_note) VALUES (?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(entity_id, field, source_ref) "
                        "DO UPDATE SET normalized_value=excluded.normalized_value, original_value=excluded."
                        "original_value, retrieved_at=excluded.retrieved_at, status=excluded.status, "
                        "conflict_note=excluded.conflict_note",
                        (
                            entity_id,
                            f.field,
                            json.dumps(o.value, ensure_ascii=False),
                            json.dumps(o.original, ensure_ascii=False, default=str),
                            o.provider,
                            o.source_ref,
                            o.source_url,
                            o.retrieved_at,
                            None,
                            "api_field",
                            o.status,
                            f.note if f.conflict else None,
                        ),
                    )
        return entity_id

    def observations(self, entity_id: str) -> list[dict[str, Any]]:
        return [
            dict(r)
            for r in self.db.query(
                "SELECT field, normalized_value, original_value, provider, source_ref, source_url, retrieved_at, "
                "extraction_method, status, conflict_note FROM field_observations WHERE entity_id = ? "
                "ORDER BY field, id",
                (entity_id,),
            )
        ]

    def counts(self) -> dict[str, int]:
        out = {}
        for table in (
            "entities",
            "entity_sources",
            "source_records",
            "raw_payloads",
            "field_observations",
            "api_cache",
            "reports",
            "library_items",
            "collections",
            "search_history",
        ):
            out[table] = self.db.one(f"SELECT COUNT(*) AS n FROM {table}")["n"]  # noqa: S608 - fixed table names
        return out
