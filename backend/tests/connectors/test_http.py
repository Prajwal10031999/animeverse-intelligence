from __future__ import annotations

import httpx
import pytest

from animeverse.db import Database
from animeverse.http import SafeHttpClient, SourceError

pytestmark = pytest.mark.anyio


async def _no_sleep(_s):
    return None


def make(handler, db=None, sleeps=None):
    async def sleep(s):
        if sleeps is not None:
            sleeps.append(s)

    return SafeHttpClient(db, "AnimeVerseTest/1.0 (test)", transport=httpx.MockTransport(handler), sleep=sleep)


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "h.sqlite3")
    d.migrate()
    yield d
    d.close()


async def test_blocks_non_allow_listed_hosts_and_schemes():
    c = make(lambda r: httpx.Response(200, json={}))
    for url in ("https://evil.example/x", "http://api.jikan.moe/v4/anime", "https://api.jikan.moe:8443/v4",
                "https://user:pw@api.jikan.moe/v4", "https://graphql.anilist.co/"):
        with pytest.raises(SourceError) as e:
            await c.request_json("jikan", "GET", url)
        assert e.value.kind == "blocked"


async def test_redirect_to_other_host_is_blocked():
    c = make(lambda r: httpx.Response(302, headers={"Location": "https://169.254.169.254/latest"}))
    with pytest.raises(SourceError) as e:
        await c.request_json("jikan", "GET", "https://api.jikan.moe/v4/anime")
    assert e.value.kind == "blocked"


async def test_redirect_within_allow_list_is_followed():
    def h(r):
        if r.url.host == "kitsu.io":
            return httpx.Response(301, headers={"Location": "https://kitsu.app/api/edge/anime"})
        return httpx.Response(200, json={"data": []})

    res = await make(h).request_json("kitsu", "GET", "https://kitsu.io/api/edge/anime")
    assert res.url.startswith("https://kitsu.app/")


async def test_user_agent_and_accept_headers_sent():
    seen = {}

    def h(r):
        seen.update(r.headers)
        return httpx.Response(200, json={})

    await make(h).request_json("kitsu", "GET", "https://kitsu.io/api/edge/anime")
    assert seen["user-agent"].startswith("AnimeVerseTest/") and seen["accept"] == "application/vnd.api+json"


async def test_retry_after_respected_then_success():
    calls, sleeps = [], []

    def h(r):
        calls.append(1)
        return httpx.Response(429, headers={"Retry-After": "3"}) if len(calls) == 1 else httpx.Response(200, json=[1])

    res = await make(h, sleeps=sleeps).request_json("jikan", "GET", "https://api.jikan.moe/v4/anime")
    assert res.data == [1] and len(calls) == 2 and 3.0 in sleeps


async def test_long_retry_after_is_not_slept_through():
    calls = []

    def h(r):
        calls.append(1)
        return httpx.Response(429, headers={"Retry-After": "120"})

    with pytest.raises(SourceError) as e:
        await make(h).request_json("jikan", "GET", "https://api.jikan.moe/v4/anime")
    assert e.value.kind == "rate_limited" and len(calls) == 1


async def test_server_errors_retried_then_fail():
    calls = []

    def h(r):
        calls.append(1)
        return httpx.Response(503)

    with pytest.raises(SourceError) as e:
        await make(h).request_json("jikan", "GET", "https://api.jikan.moe/v4/anime")
    assert e.value.kind == "unavailable" and len(calls) == 3  # 1 + max_retries(2)


@pytest.mark.parametrize("status,kind", [(400, "client_error"), (404, "not_found"), (403, "auth")])
async def test_client_errors_not_retried(status, kind):
    calls = []

    def h(r):
        calls.append(1)
        return httpx.Response(status, json={})

    with pytest.raises(SourceError) as e:
        await make(h).request_json("jikan", "GET", "https://api.jikan.moe/v4/anime/1")
    assert e.value.kind == kind and len(calls) == 1


async def test_timeout_and_connection_errors():
    def timeout(r):
        raise httpx.ReadTimeout("t", request=r)

    with pytest.raises(SourceError) as e:
        await make(timeout).request_json("jikan", "GET", "https://api.jikan.moe/v4/anime")
    assert e.value.kind == "timeout"

    def down(r):
        raise httpx.ConnectError("x", request=r)

    with pytest.raises(SourceError) as e:
        await make(down).request_json("jikan", "GET", "https://api.jikan.moe/v4/anime")
    assert e.value.kind == "unavailable"


async def test_malformed_json_and_size_limit(monkeypatch):
    with pytest.raises(SourceError) as e:
        await make(lambda r: httpx.Response(200, content=b"<html>")).request_json(
            "jikan", "GET", "https://api.jikan.moe/v4/anime")
    assert e.value.kind == "bad_response"
    import animeverse.http as h

    monkeypatch.setattr(h, "MAX_BODY_BYTES", 100)
    with pytest.raises(SourceError) as e:
        await make(lambda r: httpx.Response(200, content=b"[" + b"1," * 200 + b"1]")).request_json(
            "jikan", "GET", "https://api.jikan.moe/v4/anime")
    assert "size limit" in e.value.message


async def test_cache_hit_and_expiry_purge(db):
    calls = []

    def h(r):
        calls.append(1)
        return httpx.Response(200, json={"n": len(calls)})

    c = make(h, db=db)
    a = await c.request_json("jikan", "GET", "https://api.jikan.moe/v4/anime", params={"q": "x"})
    b = await c.request_json("jikan", "GET", "https://api.jikan.moe/v4/anime", params={"q": "x"})
    assert a.cached is False and b.cached is True and b.data == {"n": 1} and len(calls) == 1
    db.execute("UPDATE api_cache SET expires_at = 0")
    assert c.purge_expired_cache() == 1


async def test_network_result_callback():
    events = []
    c = make(lambda r: httpx.Response(503))
    c.on_network_result = lambda p, ok, d: events.append((p, ok))
    with pytest.raises(SourceError):
        await c.request_json("jikan", "GET", "https://api.jikan.moe/v4/anime")
    assert events == [("jikan", False)]
