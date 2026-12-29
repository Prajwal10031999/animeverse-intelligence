"""Personal library: favourites, reading/watch lists, status, notes, collections, search history. Local only."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

from ..db import Database, utc_now
from ..models.domain import parse_ref

STATUSES = ("planned", "current", "completed", "on_hold", "dropped")
LISTS = ("reading", "watching")


class LibraryItemIn(BaseModel):
    entity_ref: str = Field(min_length=3, max_length=120)
    title: str = Field(min_length=1, max_length=300)
    content_type: str | None = Field(default=None, max_length=40)
    media_type: str | None = Field(default=None, pattern=r"^(anime|manga)$")
    cover_url: str | None = Field(default=None, max_length=500)
    favorite: bool = False
    list_name: str | None = Field(default=None, pattern=r"^(reading|watching)$")
    status: str | None = Field(default=None, pattern=r"^(planned|current|completed|on_hold|dropped)$")
    notes: str = Field(default="", max_length=5000)

    @field_validator("entity_ref")
    @classmethod
    def _ref(cls, v: str) -> str:
        parse_ref(v)
        return v

    @field_validator("cover_url")
    @classmethod
    def _cover(cls, v: str | None) -> str | None:
        from ..sources.base import safe_image

        return safe_image(v) if v else None


class LibraryItemPatch(BaseModel):
    favorite: bool | None = None
    list_name: str | None = Field(default=None, pattern=r"^(reading|watching|none)$")
    status: str | None = Field(default=None, pattern=r"^(planned|current|completed|on_hold|dropped|none)$")
    notes: str | None = Field(default=None, max_length=5000)


class CollectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=500)


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    pass


class LibraryService:
    def __init__(self, db: Database):
        self.db = db

    def _item(self, item_id: int) -> dict[str, Any]:
        row = self.db.one("SELECT * FROM library_items WHERE id = ?", (item_id,))
        if row is None:
            raise NotFoundError("Library item not found")
        d = dict(row)
        d["favorite"] = bool(d["favorite"])
        d["collections"] = [
            r["collection_id"]
            for r in self.db.query("SELECT collection_id FROM collection_items WHERE library_item_id = ?", (item_id,))
        ]
        return d

    def list(self) -> dict[str, Any]:
        items = [self._item(r["id"]) for r in self.db.query("SELECT id FROM library_items ORDER BY updated_at DESC")]
        cols = []
        for c in self.db.query("SELECT * FROM collections ORDER BY name"):
            d = dict(c)
            d["item_ids"] = [
                r["library_item_id"]
                for r in self.db.query(
                    "SELECT library_item_id FROM collection_items WHERE collection_id = ?", (c["id"],)
                )
            ]
            cols.append(d)
        return {"items": items, "collections": cols}

    def get_by_ref(self, ref: str) -> dict[str, Any] | None:
        row = self.db.one("SELECT id FROM library_items WHERE entity_ref = ?", (ref,))
        return self._item(row["id"]) if row else None

    def upsert(self, data: LibraryItemIn) -> dict[str, Any]:
        now = utc_now()
        existing = self.db.one("SELECT id FROM library_items WHERE entity_ref = ?", (data.entity_ref,))
        if existing:
            self.db.execute(
                "UPDATE library_items SET title=?, content_type=?, media_type=?, cover_url=?, favorite=?, list_name=?, "
                "status=?, notes=?, updated_at=? WHERE id=?",
                (
                    data.title,
                    data.content_type,
                    data.media_type,
                    data.cover_url,
                    int(data.favorite),
                    data.list_name,
                    data.status,
                    data.notes,
                    now,
                    existing["id"],
                ),
            )
            return self._item(existing["id"])
        cur = self.db.execute(
            "INSERT INTO library_items(entity_ref, title, content_type, media_type, cover_url, favorite, list_name, "
            "status, notes, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                data.entity_ref,
                data.title,
                data.content_type,
                data.media_type,
                data.cover_url,
                int(data.favorite),
                data.list_name,
                data.status,
                data.notes,
                now,
                now,
            ),
        )
        return self._item(cur.lastrowid)

    def patch(self, item_id: int, patch: LibraryItemPatch) -> dict[str, Any]:
        self._item(item_id)
        sets, params = [], []
        if patch.favorite is not None:
            sets.append("favorite = ?")
            params.append(int(patch.favorite))
        if patch.list_name is not None:
            sets.append("list_name = ?")
            params.append(None if patch.list_name == "none" else patch.list_name)
        if patch.status is not None:
            sets.append("status = ?")
            params.append(None if patch.status == "none" else patch.status)
        if patch.notes is not None:
            sets.append("notes = ?")
            params.append(patch.notes)
        if sets:
            sets.append("updated_at = ?")
            params.extend([utc_now(), item_id])
            self.db.execute(f"UPDATE library_items SET {', '.join(sets)} WHERE id = ?", tuple(params))  # noqa: S608
        return self._item(item_id)

    def delete(self, item_id: int) -> None:
        if self.db.execute("DELETE FROM library_items WHERE id = ?", (item_id,)).rowcount == 0:
            raise NotFoundError("Library item not found")

    def create_collection(self, data: CollectionIn) -> dict[str, Any]:
        if self.db.one("SELECT id FROM collections WHERE name = ?", (data.name,)):
            raise ConflictError("A collection with this name already exists")
        cur = self.db.execute(
            "INSERT INTO collections(name, description, created_at) VALUES (?,?,?)",
            (data.name, data.description, utc_now()),
        )
        return {"id": cur.lastrowid, "name": data.name, "description": data.description, "item_ids": []}

    def delete_collection(self, cid: int) -> None:
        if self.db.execute("DELETE FROM collections WHERE id = ?", (cid,)).rowcount == 0:
            raise NotFoundError("Collection not found")

    def add_to_collection(self, cid: int, item_id: int) -> None:
        if not self.db.one("SELECT id FROM collections WHERE id = ?", (cid,)):
            raise NotFoundError("Collection not found")
        self._item(item_id)
        self.db.execute(
            "INSERT OR IGNORE INTO collection_items(collection_id, library_item_id, added_at) VALUES (?,?,?)",
            (cid, item_id, utc_now()),
        )

    def remove_from_collection(self, cid: int, item_id: int) -> None:
        self.db.execute("DELETE FROM collection_items WHERE collection_id = ? AND library_item_id = ?", (cid, item_id))

    def history(self, limit: int = 20) -> list[dict[str, Any]]:
        rows = self.db.query(
            "SELECT query, filter, MAX(created_at) AS last FROM search_history GROUP BY query, filter "
            "ORDER BY last DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in rows]

    def clear_history(self) -> int:
        return self.db.execute("DELETE FROM search_history").rowcount

    def clear_all(self) -> dict[str, int]:
        with self.db.tx() as c:
            n_items = c.execute("DELETE FROM library_items").rowcount
            n_cols = c.execute("DELETE FROM collections").rowcount
            n_hist = c.execute("DELETE FROM search_history").rowcount
        return {"library_items": n_items, "collections": n_cols, "search_history": n_hist}
