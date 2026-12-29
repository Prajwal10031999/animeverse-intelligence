"""Shared fixtures. All HTTP is served by httpx.MockTransport with *synthetic* responses modelled on the
MediaWiki Action API (formatversion=2) documentation. They are not recordings of real responses."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from wikipedia_mcp.client import WikipediaClient
from wikipedia_mcp.config import Settings

BERSERK_TEXT = (
    "Berserk is a Japanese manga series written and illustrated by Kentaro Miura.\n\n"
    "== Plot ==\nGuts, a mercenary, wanders a dark medieval world.\n\n"
    "=== Golden Age ===\nGuts joins the Band of the Hawk.\n\n"
    "== Media ==\nThe manga was adapted into several anime series."
)


def page_berserk(**extra):
    page = {
        "pageid": 1188452,
        "ns": 0,
        "title": "Berserk (manga)",
        "extract": BERSERK_TEXT,
        "fullurl": "https://en.wikipedia.org/wiki/Berserk_(manga)",
        "touched": "2026-10-01T10:00:00Z",
        "lastrevid": 123456789,
        "length": 98765,
        "revisions": [{"revid": 123456789, "parentid": 123456700, "timestamp": "2026-09-30T08:00:00Z"}],
    }
    page.update(extra)
    return page


def default_handler(request: httpx.Request) -> httpx.Response:
    p = dict(request.url.params)
    if p.get("generator") == "search":
        if p.get("gsrsearch") == "nothingmatchesthis":
            return httpx.Response(200, json={"batchcomplete": True})
        return httpx.Response(
            200,
            json={
                "batchcomplete": True,
                "query": {
                    "pages": [
                        {
                            "pageid": 2,
                            "ns": 0,
                            "title": "Berserk",
                            "index": 2,
                            "extract": "Berserk may refer to:",
                            "fullurl": "https://en.wikipedia.org/wiki/Berserk",
                            "pageprops": {"disambiguation": ""},
                        },
                        {
                            "pageid": 1188452,
                            "ns": 0,
                            "title": "Berserk (manga)",
                            "index": 1,
                            "extract": "Berserk is a Japanese manga series.",
                            "fullurl": "https://en.wikipedia.org/wiki/Berserk_(manga)",
                        },
                    ]
                },
            },
        )
    if p.get("generator") == "links":
        return httpx.Response(
            200,
            json={
                "query": {
                    "pages": [
                        {
                            "pageid": 10,
                            "ns": 0,
                            "title": "Kentaro Miura",
                            "extract": "Kentaro Miura was a manga artist.",
                            "fullurl": "https://en.wikipedia.org/wiki/Kentaro_Miura",
                        },
                        {"ns": 0, "title": "Some missing page", "missing": True},
                    ]
                }
            },
        )
    titles = p.get("titles")
    if titles in {"Does Not Exist Page", "Missing"}:
        return httpx.Response(200, json={"query": {"pages": [{"ns": 0, "title": titles, "missing": True}]}})
    if titles == "Berserk manga":
        return httpx.Response(
            200,
            json={
                "query": {
                    "redirects": [{"from": "Berserk manga", "to": "Berserk (manga)"}],
                    "pages": [page_berserk()],
                }
            },
        )
    if "categories" in p.get("prop", ""):
        return httpx.Response(
            200,
            json={
                "query": {
                    "pages": [
                        page_berserk(
                            categories=[{"ns": 14, "title": "Category:Dark fantasy anime and manga"}],
                            langlinks=[
                                {
                                    "lang": "ja",
                                    "title": "ベルセルク",
                                    "url": "https://ja.wikipedia.org/wiki/x",
                                }
                            ],
                        )
                    ]
                }
            },
        )
    return httpx.Response(200, json={"query": {"pages": [page_berserk()]}})


class Recorder:
    def __init__(self, handler=default_handler):
        self.handler = handler
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.handler(request)


async def _no_sleep(_seconds: float) -> None:
    return None


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def make_client():
    clients = []

    def _make(handler=default_handler, **settings):
        rec = Recorder(handler)
        s = Settings(min_interval_seconds=0.0, **settings)
        c = WikipediaClient(settings=s, transport=httpx.MockTransport(rec), sleep=_no_sleep)
        clients.append(c)
        return c, rec

    yield _make


live = pytest.mark.skipif(
    os.environ.get("ANIMEVERSE_LIVE_TESTS") != "1",
    reason="live test: set ANIMEVERSE_LIVE_TESTS=1 to call the real Wikipedia API",
)
