"""Starlette application: versioned REST API under /api/v1 plus the built React SPA."""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import logging
from pathlib import Path
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError, field_validator
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .. import APP_NAME, __version__
from ..agent.orchestrator import ReportAgent
from ..config import Settings
from ..db import Database
from ..db.repository import EntityRepository
from ..evidence.evidence import PROVIDER_NAMES
from ..http import POLICIES, SafeHttpClient, SourceError, within_budget
from ..llm.providers import LLMProvider, build_provider
from ..models.domain import CONTENT_LABELS, parse_ref
from ..services.entities import EntityNotFound, EntityService, ProviderDisabled
from ..services.library import (
    CollectionIn,
    ConflictError,
    LibraryItemIn,
    LibraryItemPatch,
    LibraryService,
    NotFoundError,
)
from ..services.people import PeopleService
from ..services.search import FILTERS, SearchService
from ..sources.registry import SourceRegistry
from ..sources.wikipedia_mcp import McpSupervisor
from .errors import (
    ApiError,
    handle_api_error,
    handle_source_error,
    handle_unexpected,
    handle_validation_error,
)
from .openapi import build_openapi
from .security import SecurityMiddleware

log = logging.getLogger("animeverse.api")


# ---------------------------------------------------------------------------- request models
class SearchParams(BaseModel):
    q: str = Field(min_length=1, max_length=200)
    type: str = "all"
    limit: int = Field(default=12, ge=1, le=30)

    @field_validator("q")
    @classmethod
    def _q(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("query must not be empty")
        if any(ord(c) < 32 for c in v):
            raise ValueError("query contains control characters")
        return v

    @field_validator("type")
    @classmethod
    def _t(cls, v: str) -> str:
        if v not in FILTERS:
            raise ValueError(f"type must be one of {', '.join(FILTERS)}")
        return v


class ReportRequest(BaseModel):
    entity_ref: str = Field(min_length=3, max_length=120)
    depth: Literal["quick", "deep"] = "quick"
    spoiler_mode: Literal["safe", "full"] = "safe"
    refresh: bool = False

    @field_validator("entity_ref")
    @classmethod
    def _ref(cls, v: str) -> str:
        provider, kind, _ = parse_ref(v)
        if kind not in ("anime", "manga") or provider == "wikipedia":
            raise ValueError("reports are available for anime/manga works")
        return v


class SourcePatch(BaseModel):
    enabled: bool


class CollectionItemIn(BaseModel):
    item_id: int = Field(ge=1)


async def _no_sleep(_seconds: float) -> None:
    return None


class Services:
    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None,
        supervisor: McpSupervisor | None,
        llm: LLMProvider | None,
    ):
        self.settings = settings
        self.db = Database(settings.db_path if settings.mode != "memory" else ":memory:")
        self.migrations = self.db.migrate()
        policies = None
        if settings.mode == "test":  # no artificial waits in automated tests
            policies = {k: dataclasses.replace(p, min_interval=0.0) for k, p in POLICIES.items()}
        sleep = _no_sleep if settings.mode == "test" else asyncio.sleep
        self.http = SafeHttpClient(
            self.db, settings.user_agent, transport=transport, policies=policies, sleep=sleep
        )
        self.http.purge_expired_cache()
        self.supervisor = supervisor or McpSupervisor(settings)
        self.registry = SourceRegistry(
            self.db, self.http, self.supervisor, settings.enabled_sources, simulated=settings.mode != "live"
        )
        self.llm = llm or build_provider(settings, self.http)
        self.entities = EntityService(self.db, self.registry)
        self.search = SearchService(self.db, self.registry)
        self.people = PeopleService(self.registry)
        self.library = LibraryService(self.db)
        self.reports = ReportAgent(self.db, self.entities, self.registry, self.llm)
        self.repo = EntityRepository(self.db)

    async def close(self) -> None:
        await self.supervisor.stop()
        await self.http.aclose()
        self.db.close()


def svc(request: Request) -> Services:
    return request.app.state.services


async def body_model(request: Request, model: type[BaseModel]) -> Any:
    try:
        data = await request.json()
    except ValueError:
        raise ApiError(400, "invalid_json", "Request body must be valid JSON.") from None
    return model.model_validate(data)


def ref_param(request: Request) -> str:
    ref = request.path_params["ref"]
    try:
        parse_ref(ref)
    except ValueError as exc:
        raise ApiError(400, "invalid_reference", str(exc)) from None
    return ref


def int_param(request: Request, name: str) -> int:
    raw = request.path_params[name]
    if not str(raw).isdigit():
        raise ApiError(400, "invalid_id", f"{name} must be a positive integer")
    return int(raw)


# ---------------------------------------------------------------------------- handlers
async def health(request: Request) -> JSONResponse:
    s = svc(request)
    return JSONResponse(
        {
            "status": "ok",
            "app": APP_NAME,
            "version": __version__,
            "mode": s.settings.mode,
            "database": {"ok": True, "migrations_applied": s.db.applied_migrations()},
            "wikipedia_mcp": {"running": s.supervisor.running, "last_error": s.supervisor.last_error},
            "llm": s.llm.status(),
            "settings": s.settings.public_dict(),
        }
    )


async def sources_list(request: Request) -> JSONResponse:
    s = svc(request)
    return JSONResponse(
        {
            "sources": s.registry.describe(),
            "llm": s.llm.status(),
            "states_legend": {
                "connected_verified": "A real request to this source succeeded from this installation.",
                "configured_not_verified": "Enabled, but no live request has succeeded yet.",
                "temporarily_unavailable": "The last live request failed (network, rate limit or outage).",
                "missing_credentials": "Requires a key or setting that is not configured.",
                "disabled": "Turned off in settings.",
                "not_implemented": "Planned extension point; nothing is fetched.",
            },
        }
    )


async def source_check(request: Request) -> JSONResponse:
    s = svc(request)
    sid = request.path_params["source"]
    if sid not in (*s.registry.adapters, "wikipedia", "official"):
        raise ApiError(404, "unknown_source", "Unknown source")
    return JSONResponse({"source": sid, **(await s.registry.check(sid))})


async def source_patch(request: Request) -> JSONResponse:
    s = svc(request)
    sid = request.path_params["source"]
    patch = await body_model(request, SourcePatch)
    try:
        s.registry.set_enabled(sid, patch.enabled)
    except KeyError:
        raise ApiError(404, "unknown_source", "Unknown or non-configurable source") from None
    return JSONResponse({"source": sid, "enabled": patch.enabled, **s.registry.status(sid)})


async def llm_status(request: Request) -> JSONResponse:
    s = svc(request)
    if request.query_params.get("check") == "1":
        return JSONResponse(await s.llm.check())
    return JSONResponse(s.llm.status())


async def search(request: Request) -> JSONResponse:
    s = svc(request)
    params = SearchParams.model_validate(dict(request.query_params))
    fast = request.query_params.get("fast") == "1"
    if request.query_params.get("record", "1") == "1" and not fast:
        s.search.record_history(params.q, params.type)
    return JSONResponse(await s.search.search(params.q, params.type, params.limit, fast=fast))


async def history(request: Request) -> JSONResponse:
    return JSONResponse({"history": svc(request).library.history()})


async def history_clear(request: Request) -> JSONResponse:
    return JSONResponse({"deleted": svc(request).library.clear_history()})


async def entity(request: Request) -> JSONResponse:
    s = svc(request)
    ref = ref_param(request)
    try:
        bundle = await s.entities.bundle(ref)
    except EntityNotFound as exc:
        raise ApiError(404, "not_found", str(exc) or "Entity not found") from None
    except ProviderDisabled as exc:
        raise ApiError(409, "source_disabled", str(exc)) from None
    bundle["library"] = s.library.get_by_ref(ref)
    return JSONResponse(bundle)


async def entity_relations(request: Request) -> JSONResponse:
    s = svc(request)
    ref = ref_param(request)
    depth = 2 if request.query_params.get("depth") == "2" else 1
    try:
        return JSONResponse(await s.entities.relation_graph(ref, depth))
    except EntityNotFound as exc:
        raise ApiError(404, "not_found", str(exc)) from None
    except ProviderDisabled as exc:
        raise ApiError(409, "source_disabled", str(exc)) from None


async def entity_evidence(request: Request) -> JSONResponse:
    s = svc(request)
    ref = ref_param(request)
    eid = s.repo.find_entity_by_refs([ref])
    if eid is None:
        raise ApiError(404, "not_loaded", "Open the entity first; no evidence has been stored for it yet.")
    return JSONResponse(
        {"entity_id": eid, "sources": s.repo.refs_for_entity(eid), "observations": s.repo.observations(eid)}
    )


async def person(request: Request) -> JSONResponse:
    s = svc(request)
    ref = ref_param(request)
    try:
        return JSONResponse(await s.people.get(ref))
    except EntityNotFound as exc:
        raise ApiError(404, "not_found", str(exc)) from None
    except ProviderDisabled as exc:
        raise ApiError(409, "source_disabled", str(exc)) from None


async def report_create(request: Request) -> JSONResponse:
    s = svc(request)
    req = await body_model(request, ReportRequest)
    try:
        report = await s.reports.create(req.entity_ref, req.depth, req.spoiler_mode, req.refresh)
    except EntityNotFound as exc:
        raise ApiError(404, "not_found", str(exc)) from None
    except ProviderDisabled as exc:
        raise ApiError(409, "source_disabled", str(exc)) from None
    return JSONResponse(report.model_dump(), status_code=201)


async def report_get(request: Request) -> JSONResponse:
    rid = request.path_params["report_id"]
    if not (rid.startswith("r_") and len(rid) <= 40 and rid[2:].isalnum()):
        raise ApiError(400, "invalid_id", "Invalid report id")
    report = svc(request).reports.get(rid)
    if report is None:
        raise ApiError(404, "not_found", "Report not found")
    return JSONResponse(report.model_dump())


async def library_list(request: Request) -> JSONResponse:
    return JSONResponse(svc(request).library.list())


async def library_by_ref(request: Request) -> JSONResponse:
    ref = request.query_params.get("ref", "")
    try:
        parse_ref(ref)
    except ValueError as exc:
        raise ApiError(400, "invalid_reference", str(exc)) from None
    return JSONResponse({"item": svc(request).library.get_by_ref(ref)})


async def library_add(request: Request) -> JSONResponse:
    item = await body_model(request, LibraryItemIn)
    return JSONResponse(svc(request).library.upsert(item), status_code=201)


async def library_patch(request: Request) -> JSONResponse:
    patch = await body_model(request, LibraryItemPatch)
    try:
        return JSONResponse(svc(request).library.patch(int_param(request, "item_id"), patch))
    except NotFoundError as exc:
        raise ApiError(404, "not_found", str(exc)) from None


async def library_delete(request: Request) -> Response:
    try:
        svc(request).library.delete(int_param(request, "item_id"))
    except NotFoundError as exc:
        raise ApiError(404, "not_found", str(exc)) from None
    return Response(status_code=204)


async def library_clear(request: Request) -> JSONResponse:
    return JSONResponse({"deleted": svc(request).library.clear_all()})


async def collection_create(request: Request) -> JSONResponse:
    data = await body_model(request, CollectionIn)
    try:
        return JSONResponse(svc(request).library.create_collection(data), status_code=201)
    except ConflictError as exc:
        raise ApiError(409, "conflict", str(exc)) from None


async def collection_delete(request: Request) -> Response:
    try:
        svc(request).library.delete_collection(int_param(request, "collection_id"))
    except NotFoundError as exc:
        raise ApiError(404, "not_found", str(exc)) from None
    return Response(status_code=204)


async def collection_add_item(request: Request) -> JSONResponse:
    data = await body_model(request, CollectionItemIn)
    try:
        svc(request).library.add_to_collection(int_param(request, "collection_id"), data.item_id)
    except NotFoundError as exc:
        raise ApiError(404, "not_found", str(exc)) from None
    return JSONResponse({"ok": True}, status_code=201)


async def collection_remove_item(request: Request) -> Response:
    svc(request).library.remove_from_collection(int_param(request, "collection_id"), int_param(request, "item_id"))
    return Response(status_code=204)


async def featured(request: Request) -> JSONResponse:
    """Trending works from AniList (real source data) — or an explicit empty state."""
    s = svc(request)
    out: dict[str, Any] = {
        "source": "AniList trending",
        "provider": "anilist",
        "anime": [],
        "manga": [],
        "available": False,
        "note": None,
    }
    if not s.registry.is_enabled("anilist"):
        out["note"] = "AniList is disabled, so trending titles are unavailable."
        return JSONResponse(out)
    try:
        for kind in ("anime", "manga"):
            recs = await within_budget(
                s.http, "anilist", 8.0, lambda k=kind: s.registry.adapters["anilist"].trending(k, 10)  # type: ignore[attr-defined]
            )
            out[kind] = [
                {
                    "ref": r.ref,
                    "title": r.titles.english or r.titles.preferred,
                    "cover_url": r.cover_url,
                    "content_label": CONTENT_LABELS[r.content_type],
                    "year": r.start_date.year,
                    "status": r.status.value,
                }
                for r in recs
                if not r.is_adult
            ]
        out["available"] = True
    except SourceError as exc:
        out["note"] = f"Trending titles are unavailable right now ({exc.message})."
    return JSONResponse(out)


async def recent(request: Request) -> JSONResponse:
    s = svc(request)
    rows = s.db.query(
        "SELECT e.primary_ref AS ref, e.preferred_title AS title, e.content_type, e.updated_at, "
        "(SELECT record_json FROM source_records sr WHERE sr.ref = e.primary_ref) AS rec "
        "FROM entities e WHERE e.kind = 'work' ORDER BY e.updated_at DESC LIMIT 12"
    )
    import json as _json

    items = []
    for r in rows:
        cover = None
        if r["rec"]:
            with contextlib.suppress(ValueError):
                cover = _json.loads(r["rec"]).get("cover_url")
        items.append(
            {
                "ref": r["ref"],
                "title": r["title"],
                "content_type": r["content_type"],
                "viewed_at": r["updated_at"],
                "cover_url": cover,
            }
        )
    return JSONResponse({"items": items})


async def stats(request: Request) -> JSONResponse:
    s = svc(request)
    return JSONResponse(
        {"counts": s.repo.counts(), "database_path": "data/animeverse.sqlite3", "providers": PROVIDER_NAMES}
    )


async def cache_clear(request: Request) -> JSONResponse:
    s = svc(request)
    n = s.db.execute("DELETE FROM api_cache").rowcount
    return JSONResponse({"deleted": n})


async def openapi(request: Request) -> JSONResponse:
    return JSONResponse(build_openapi())


async def api_not_found(request: Request) -> JSONResponse:
    raise ApiError(404, "not_found", "Unknown API endpoint")


# ---------------------------------------------------------------------------- SPA
def spa_routes(dist: Path) -> list:
    index = dist / "index.html"

    async def spa(request: Request) -> Response:
        if index.is_file():
            return FileResponse(index, media_type="text/html")
        return HTMLResponse(
            "<!doctype html><title>AnimeVerse Intelligence</title><body style='font-family:system-ui;padding:2rem'>"
            "<h1>AnimeVerse Intelligence API is running</h1><p>The web interface has not been built yet. Run "
            "<code>scripts\\setup.ps1</code> (Windows) or <code>scripts/setup.sh</code>, then restart.</p>"
            "<p>API health: <a href='/api/v1/health'>/api/v1/health</a></p></body>",
            status_code=200,
        )

    routes: list = []
    if (dist / "assets").is_dir():
        routes.append(Mount("/assets", app=StaticFiles(directory=dist / "assets"), name="assets"))
    for name in ("favicon.svg",):
        if (dist / name).is_file():
            routes.append(Route(f"/{name}", lambda r, n=name: FileResponse(dist / n)))
    routes.append(Route("/{path:path}", spa, methods=["GET"]))
    return routes


def create_app(
    settings: Settings | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    supervisor: McpSupervisor | None = None,
    llm: LLMProvider | None = None,
    start_mcp: bool = True,
) -> Starlette:
    settings = settings or Settings.from_env()

    @contextlib.asynccontextmanager
    async def lifespan(app: Starlette):
        services = Services(settings, transport, supervisor, llm)
        app.state.services = services
        if start_mcp and services.registry.is_enabled("wikipedia"):
            services.supervisor.start()
        log.info("%s %s ready (mode=%s, llm=%s)", APP_NAME, __version__, settings.mode, services.llm.name)
        try:
            yield
        finally:
            await services.close()

    v1 = [
        Route("/health", health),
        Route("/openapi.json", openapi),
        Route("/sources", sources_list),
        Route("/sources/{source}/check", source_check, methods=["POST"]),
        Route("/sources/{source}", source_patch, methods=["PATCH"]),
        Route("/llm/status", llm_status),
        Route("/search", search),
        Route("/search/history", history),
        Route("/search/history", history_clear, methods=["DELETE"]),
        Route("/featured", featured),
        Route("/recent", recent),
        Route("/stats", stats),
        Route("/cache", cache_clear, methods=["DELETE"]),
        Route("/entities/{ref}", entity),
        Route("/entities/{ref}/relations", entity_relations),
        Route("/entities/{ref}/evidence", entity_evidence),
        Route("/people/{ref}", person),
        Route("/reports", report_create, methods=["POST"]),
        Route("/reports/{report_id}", report_get),
        Route("/library", library_list),
        Route("/library", library_add, methods=["POST"]),
        Route("/library/by-ref", library_by_ref),
        Route("/library/clear", library_clear, methods=["POST"]),
        Route("/library/{item_id}", library_patch, methods=["PATCH"]),
        Route("/library/{item_id}", library_delete, methods=["DELETE"]),
        Route("/collections", collection_create, methods=["POST"]),
        Route("/collections/{collection_id}", collection_delete, methods=["DELETE"]),
        Route("/collections/{collection_id}/items", collection_add_item, methods=["POST"]),
        Route("/collections/{collection_id}/items/{item_id}", collection_remove_item, methods=["DELETE"]),
        Route("/{rest:path}", api_not_found, methods=["GET", "POST", "PATCH", "DELETE", "PUT"]),
    ]
    routes = [Mount("/api/v1", routes=v1), *spa_routes(settings.frontend_dist)]
    origins = set(settings.allowed_origins) | set(settings.self_origins)
    hosts = {f"{h}:{settings.port}" for h in ("127.0.0.1", "localhost", settings.host)} | {"127.0.0.1", "localhost"}
    if settings.mode != "live":
        hosts.add("testserver")  # Starlette TestClient
    middleware = [
        Middleware(SecurityMiddleware, allowed_hosts=hosts, allowed_origins=origins),
        Middleware(
            CORSMiddleware,
            allow_origins=sorted(settings.allowed_origins),
            allow_credentials=False,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Content-Type", "X-AnimeVerse-Client"],
            max_age=600,
        ),
    ]
    app = Starlette(
        routes=routes,
        middleware=middleware,
        lifespan=lifespan,
        exception_handlers={
            ApiError: handle_api_error,
            ValidationError: handle_validation_error,
            SourceError: handle_source_error,
            Exception: handle_unexpected,
        },
    )
    return app
