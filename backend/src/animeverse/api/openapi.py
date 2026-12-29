"""OpenAPI 3.1 document generated from the Pydantic request models (kept next to the routes it describes)."""

from __future__ import annotations

from typing import Any

from .. import __version__

ERROR = {"$ref": "#/components/schemas/Error"}


def _resp(desc: str, code: str = "200") -> dict[str, Any]:
    return {
        code: {"description": desc},
        "4XX": {"description": "Client error", "content": {"application/json": {"schema": ERROR}}},
        "5XX": {"description": "Server or source error", "content": {"application/json": {"schema": ERROR}}},
    }


def _body(model) -> dict[str, Any]:
    return {"required": True, "content": {"application/json": {"schema": model.model_json_schema()}}}


def build_openapi() -> dict[str, Any]:
    from ..services.library import CollectionIn, LibraryItemIn, LibraryItemPatch
    from .app import CollectionItemIn, ReportRequest, SearchParams, SourcePatch

    ref = {
        "name": "ref",
        "in": "path",
        "required": True,
        "schema": {"type": "string", "example": "anilist:manga:30002"},
    }
    mutating_header = {
        "name": "X-AnimeVerse-Client",
        "in": "header",
        "required": True,
        "schema": {"type": "string", "enum": ["web"]},
    }
    search_schema = SearchParams.model_json_schema()["properties"]
    paths: dict[str, Any] = {
        "/api/v1/health": {"get": {"summary": "Service health", "responses": _resp("Health")}},
        "/api/v1/sources": {"get": {"summary": "Source registry with evidence-based health", "responses": _resp("OK")}},
        "/api/v1/sources/{source}/check": {
            "post": {
                "summary": "Run a live health check",
                "parameters": [
                    {"name": "source", "in": "path", "required": True, "schema": {"type": "string"}},
                    mutating_header,
                ],
                "responses": _resp("Result"),
            }
        },
        "/api/v1/sources/{source}": {
            "patch": {
                "summary": "Enable/disable a source",
                "parameters": [
                    {"name": "source", "in": "path", "required": True, "schema": {"type": "string"}},
                    mutating_header,
                ],
                "requestBody": _body(SourcePatch),
                "responses": _resp("Updated"),
            }
        },
        "/api/v1/llm/status": {
            "get": {"summary": "LLM provider status (?check=1 for a live check)", "responses": _resp("OK")}
        },
        "/api/v1/search": {
            "get": {
                "summary": "Universal search",
                "parameters": [
                    {"name": k, "in": "query", "required": k == "q", "schema": v} for k, v in search_schema.items()
                ],
                "responses": _resp("Results with provider status and ambiguity flag"),
            }
        },
        "/api/v1/search/history": {
            "get": {"summary": "Recent searches", "responses": _resp("OK")},
            "delete": {
                "summary": "Clear search history",
                "parameters": [mutating_header],
                "responses": _resp("Deleted"),
            },
        },
        "/api/v1/featured": {
            "get": {"summary": "AniList trending titles (or explicit empty state)", "responses": _resp("OK")}
        },
        "/api/v1/recent": {"get": {"summary": "Recently viewed works", "responses": _resp("OK")}},
        "/api/v1/stats": {"get": {"summary": "Local database counts", "responses": _resp("OK")}},
        "/api/v1/cache": {
            "delete": {
                "summary": "Clear cached API responses",
                "parameters": [mutating_header],
                "responses": _resp("Deleted"),
            }
        },
        "/api/v1/entities/{ref}": {
            "get": {
                "summary": "Work detail bundle with field-level provenance",
                "parameters": [ref],
                "responses": _resp("Bundle"),
            }
        },
        "/api/v1/entities/{ref}/relations": {
            "get": {
                "summary": "Relation graph",
                "parameters": [ref, {"name": "depth", "in": "query", "schema": {"type": "integer", "enum": [1, 2]}}],
                "responses": _resp("Graph"),
            }
        },
        "/api/v1/entities/{ref}/evidence": {
            "get": {"summary": "Stored field observations", "parameters": [ref], "responses": _resp("Observations")}
        },
        "/api/v1/people/{ref}": {
            "get": {"summary": "Person, studio or character page", "parameters": [ref], "responses": _resp("Entity")}
        },
        "/api/v1/reports": {
            "post": {
                "summary": "Generate (or reuse) a report",
                "parameters": [mutating_header],
                "requestBody": _body(ReportRequest),
                "responses": _resp("Report", "201"),
            }
        },
        "/api/v1/reports/{report_id}": {
            "get": {
                "summary": "Fetch a stored report",
                "parameters": [{"name": "report_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": _resp("Report"),
            }
        },
        "/api/v1/library": {
            "get": {"summary": "Library items and collections", "responses": _resp("OK")},
            "post": {
                "summary": "Add or update a library item",
                "parameters": [mutating_header],
                "requestBody": _body(LibraryItemIn),
                "responses": _resp("Item", "201"),
            },
        },
        "/api/v1/library/by-ref": {
            "get": {
                "summary": "Library item for an entity ref",
                "parameters": [{"name": "ref", "in": "query", "required": True, "schema": {"type": "string"}}],
                "responses": _resp("OK"),
            }
        },
        "/api/v1/library/{item_id}": {
            "patch": {
                "summary": "Update favourite/list/status/notes",
                "parameters": [
                    {"name": "item_id", "in": "path", "required": True, "schema": {"type": "integer"}},
                    mutating_header,
                ],
                "requestBody": _body(LibraryItemPatch),
                "responses": _resp("Item"),
            },
            "delete": {
                "summary": "Remove from library",
                "parameters": [
                    {"name": "item_id", "in": "path", "required": True, "schema": {"type": "integer"}},
                    mutating_header,
                ],
                "responses": _resp("Deleted", "204"),
            },
        },
        "/api/v1/library/clear": {
            "post": {
                "summary": "Delete ALL library items, collections and history",
                "parameters": [mutating_header],
                "responses": _resp("Deleted"),
            }
        },
        "/api/v1/collections": {
            "post": {
                "summary": "Create a collection",
                "parameters": [mutating_header],
                "requestBody": _body(CollectionIn),
                "responses": _resp("Created", "201"),
            }
        },
        "/api/v1/collections/{collection_id}": {
            "delete": {
                "summary": "Delete a collection",
                "parameters": [
                    {"name": "collection_id", "in": "path", "required": True, "schema": {"type": "integer"}},
                    mutating_header,
                ],
                "responses": _resp("Deleted", "204"),
            }
        },
        "/api/v1/collections/{collection_id}/items": {
            "post": {
                "summary": "Add item to collection",
                "parameters": [
                    {"name": "collection_id", "in": "path", "required": True, "schema": {"type": "integer"}},
                    mutating_header,
                ],
                "requestBody": _body(CollectionItemIn),
                "responses": _resp("Added", "201"),
            }
        },
    }
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "AnimeVerse Intelligence local API",
            "version": __version__,
            "description": "Local-only API (127.0.0.1). Mutating requests require the X-AnimeVerse-Client: web "
            "header and a same-origin Origin.",
        },
        "servers": [{"url": "http://127.0.0.1:8000"}],
        "paths": paths,
        "components": {
            "schemas": {
                "Error": {
                    "type": "object",
                    "properties": {
                        "error": {
                            "type": "object",
                            "properties": {"code": {"type": "string"}, "message": {"type": "string"}, "details": {}},
                        }
                    },
                }
            }
        },
    }
