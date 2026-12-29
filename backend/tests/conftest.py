from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "src"))
sys.path.insert(0, str(ROOT / "mcp_servers" / "wikipedia" / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from animeverse.config import Settings  # noqa: E402
from animeverse.http import SourceError  # noqa: E402

live = pytest.mark.skipif(os.environ.get("ANIMEVERSE_LIVE_TESTS") != "1",
                          reason="live test: set ANIMEVERSE_LIVE_TESTS=1 to call the real APIs")

BERSERK_ARTICLE = {
    "title": "Berserk (manga)", "pageid": 1188452, "url": "https://en.wikipedia.org/wiki/Berserk_(manga)",
    "extract": "", "truncated": False, "total_chars": 10, "is_disambiguation": False, "redirected_from": None,
    "revision": {"revid": 1, "timestamp": "2026-01-01T00:00:00Z"}, "last_touched": None,
    "source": {"provider": "wikipedia", "api": "x", "language": "en", "retrieved_at": "2026-10-14T00:00:00Z",
               "license": "CC BY-SA 4.0", "cached": False},
    "sections": [
        {"title": "Introduction", "level": 1, "text": "[synthetic fixture] Berserk is a Japanese manga series "
                                                       "written and illustrated by Kentaro Miura, first published "
                                                       "in 1989."},
        {"title": "Plot", "level": 2, "text": "[synthetic fixture] Guts is betrayed by his closest ally during "
                                              "the Eclipse. Late in the story a major character dies."},
        {"title": "Production", "level": 2, "text": "[synthetic fixture] Miura drew inspiration from many works."},
        {"title": "Media", "level": 2, "text": "[synthetic fixture] The manga was adapted into anime in 1997 and "
                                               "2016."},
    ],
}


class FakeSupervisor:
    """Stands in for the MCP process in API tests. Returns synthetic Wikipedia tool results."""

    def __init__(self, fail: bool = False):
        self.fail = fail
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.running = not fail
        self.tools = {"search_wikipedia", "get_wikipedia_article", "get_related_pages",
                      "get_wikipedia_page_metadata"}
        self.last_error = "simulated failure" if fail else None
        self.starts = 1

    def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    async def call_tool(self, name: str, args: dict[str, Any], timeout: float = 45.0) -> dict[str, Any]:
        self.calls.append((name, args))
        if self.fail:
            raise SourceError("wikipedia", "unavailable", "Wikipedia MCP server is not running (simulated)")
        src = {"retrieved_at": "2026-10-14T00:00:00Z"}
        if name == "search_wikipedia":
            q = args["query"].lower()
            if "berserk" in q:
                return {"query": args["query"], "source": src, "hits": [
                    {"title": "Berserk", "pageid": 5, "extract": "Berserk may refer to:", "is_disambiguation": True,
                     "url": "https://en.wikipedia.org/wiki/Berserk", "rank": 1},
                    {"title": "Berserk (manga)", "pageid": 1188452, "is_disambiguation": False, "rank": 2,
                     "url": "https://en.wikipedia.org/wiki/Berserk_(manga)",
                     "extract": BERSERK_ARTICLE["sections"][0]["text"]}]}
            if "kentaro miura" in q:
                return {"query": args["query"], "source": src, "hits": [
                    {"title": "Kentaro Miura", "pageid": 77, "is_disambiguation": False, "rank": 1,
                     "url": "https://en.wikipedia.org/wiki/Kentaro_Miura",
                     "extract": "[synthetic fixture] Kentaro Miura was a manga artist best known for Berserk."}]}
            return {"query": args["query"], "source": src, "hits": []}
        if name == "get_wikipedia_article":
            if args.get("pageid") == 1188452 or args.get("title") in ("Berserk (manga)",):
                return BERSERK_ARTICLE
            raise SourceError("wikipedia", "not_found", "[not_found] No Wikipedia article exists")
        raise SourceError("wikipedia", "unavailable", "unsupported in fake")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def settings(tmp_path) -> Settings:
    s = Settings()
    s.data_dir = tmp_path / "data"
    s.frontend_dist = tmp_path / "no-dist"
    s.mode = "test"
    s.enabled_sources = ("anilist", "jikan", "kitsu", "mangadex", "wikipedia")
    s.llm_provider = "none"
    return s


@pytest.fixture
def make_client(settings):
    """Factory for a Starlette TestClient over the full app with synthetic provider transport."""
    from fixtures.synthetic_providers import transport
    from starlette.testclient import TestClient

    from animeverse.api.app import create_app

    clients = []

    def _make(*, llm=None, supervisor=None, transport_=None, settings_=None):
        app = create_app(settings_ or settings, transport=transport_ or transport(),
                         supervisor=supervisor or FakeSupervisor(), llm=llm, start_mcp=False)
        c = TestClient(app, headers={"X-AnimeVerse-Client": "web"})
        c.__enter__()
        clients.append(c)
        return c

    yield _make
    for c in clients:
        c.__exit__(None, None, None)
