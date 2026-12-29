"""Backend integration tests: full Starlette app + services + SQLite, with SYNTHETIC provider responses.

Kitsu is simulated as down (503) in every test here, so partial-outage handling is always exercised.
"""

from __future__ import annotations

from conftest import FakeSupervisor


def test_health_and_openapi(make_client):
    c = make_client()
    h = c.get("/api/v1/health").json()
    assert h["status"] == "ok" and h["mode"] == "test"
    assert "0001_initial" in h["database"]["migrations_applied"]
    assert h["llm"]["available"] is False
    spec = c.get("/api/v1/openapi.json").json()
    assert spec["openapi"].startswith("3.1") and "/api/v1/search" in spec["paths"]


def test_search_validation_errors(make_client):
    c = make_client()
    for params in ({}, {"q": ""}, {"q": "   "}, {"q": "x", "type": "bogus"}, {"q": "x", "limit": "0"},
                   {"q": "x" * 201}):
        r = c.get("/api/v1/search", params=params)
        assert r.status_code == 422, params
        body = r.json()
        assert body["error"]["code"] == "invalid_request" and "Traceback" not in r.text


def test_search_multi_source_ambiguity_and_partial_outage(make_client):
    c = make_client()
    r = c.get("/api/v1/search", params={"q": "Berserk"})
    assert r.status_code == 200
    data = r.json()
    # manga + 1997 anime + 2016 anime: three distinct works, flagged ambiguous, never auto-picked
    refs = {x["ref"] for x in data["results"]}
    assert {"anilist:manga:30002", "anilist:anime:33", "anilist:anime:21560"} <= refs
    assert data["ambiguous"] is True and data["ambiguity_note"]
    manga = next(x for x in data["results"] if x["ref"] == "anilist:manga:30002")
    # AniList + Jikan merged ONLY because AniList declares idMal=2
    assert {s["provider"] for s in manga["sources"]} == {"anilist", "jikan"}
    assert manga["content_label"] == "Manga" and manga["year"] == 1989
    statuses = {s["provider"]: s["status"] for s in data["provider_status"]}
    assert statuses["kitsu"] == "error" and statuses["anilist"] == "ok"


def test_search_filters(make_client):
    c = make_client()
    anime = c.get("/api/v1/search", params={"q": "Berserk", "type": "anime"}).json()["results"]
    assert anime and all(x["media_type"] == "anime" for x in anime)
    manhwa = c.get("/api/v1/search", params={"q": "Solo Leveling", "type": "manhwa"}).json()["results"]
    assert [x["ref"] for x in manhwa] == ["anilist:manga:105398"]
    assert {s["provider"] for s in manhwa[0]["sources"]} == {"anilist", "jikan", "mangadex"}
    webtoon = c.get("/api/v1/search", params={"q": "Solo Leveling", "type": "webtoon"}).json()["results"]
    assert [x["ref"] for x in webtoon] == ["anilist:manga:105398"]  # MangaDex 'Long Strip' tag
    people = c.get("/api/v1/search", params={"q": "Kentaro", "type": "person"}).json()
    assert people["results"][0]["ref"] == "anilist:person:96879"


def test_search_history_recorded_and_cleared(make_client):
    c = make_client()
    c.get("/api/v1/search", params={"q": "Frieren"})
    assert c.get("/api/v1/search/history").json()["history"][0]["query"] == "Frieren"
    assert c.delete("/api/v1/search/history").json()["deleted"] >= 1
    assert c.get("/api/v1/search/history").json()["history"] == []


def test_entity_bundle_manga_with_distinct_adaptations(make_client):
    c = make_client()
    r = c.get("/api/v1/entities/anilist:manga:30002")
    assert r.status_code == 200
    b = r.json()
    assert b["content_label"] == "Manga" and b["media_type"] == "manga"
    assert b["fields"]["start_date"]["value"] == "1989-08-25"
    assert b["fields"]["start_date"]["provider"] == "anilist"
    # adaptations are separate entities with their own refs and years
    adaptations = {(a["target_ref"], a["target_year"]) for a in b["adaptations"]}
    assert ("anilist:anime:33", 1997) in adaptations and ("anilist:anime:21560", 2016) in adaptations
    # author is not assumed to be an anime director
    assert any(s["name"] == "Kentaro Miura" and s["role"] == "Story & Art" for s in b["staff"])
    assert not any(s["role"] == "Director" for s in b["staff"])
    # Wikipedia matched through MCP (fake), with an explained reason; disambiguation page skipped
    assert b["wikipedia"]["pageid"] == 1188452 and b["wikipedia"]["confidence"] == "high"
    st = {s["provider"]: s["status"] for s in b["provider_status"]}
    assert st["anilist"] == "ok" and st["jikan"] == "ok" and st["kitsu"] == "error" and st["wikipedia"] == "ok"
    assert b["confidence"]["level"] in ("strong", "moderate")
    # spoiler-flagged tags are marked
    assert any(t["is_spoiler"] for t in b["tags"])


def test_entity_conflict_is_surfaced(make_client):
    c = make_client()
    b = c.get("/api/v1/entities/anilist:anime:33").json()
    ep = b["fields"]["episodes"]
    assert ep["value"] == 25 and ep["provider"] == "anilist"  # field priority policy
    assert ep["conflict"] is True and "jikan: 26" in ep["note"]
    assert {o["provider"]: o["status"] for o in ep["observations"]} == {"anilist": "selected",
                                                                         "jikan": "conflicts"}
    ev = c.get("/api/v1/entities/anilist:anime:33/evidence").json()
    assert any(o["field"] == "episodes" and o["status"] == "conflicts" for o in ev["observations"])


def test_entity_from_secondary_provider_links_to_anilist(make_client):
    c = make_client()
    b = c.get("/api/v1/entities/jikan:manga:121496").json()
    providers = {s["provider"] for s in b["sources"]}
    assert {"jikan", "anilist", "mangadex"} <= providers  # AniList via idMal; MangaDex via its links.al
    assert b["content_label"] == "Manhwa"


def test_entity_errors(make_client):
    c = make_client()
    assert c.get("/api/v1/entities/not-a-ref").status_code == 400
    r = c.get("/api/v1/entities/anilist:manga:999999")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    c.patch("/api/v1/sources/jikan", json={"enabled": False})
    assert c.get("/api/v1/entities/jikan:manga:2").status_code == 409


def test_relations_graph(make_client):
    c = make_client()
    g = c.get("/api/v1/entities/anilist:manga:30002/relations").json()
    assert g["root"] == "anilist:manga:30002"
    assert {e["to"] for e in g["edges"]} >= {"anilist:anime:33", "anilist:anime:21560"}


def test_person_and_studio_pages(make_client):
    c = make_client()
    p = c.get("/api/v1/people/anilist:person:96879").json()
    assert p["name"] == "Kentaro Miura" and p["works"][0]["target_title"] == "Berserk"
    assert p["wikipedia"]["confidence"] == "high" and "Berserk" in p["wikipedia"]["match_reason"]
    s = c.get("/api/v1/people/anilist:studio:73").json()
    assert s["name"] == "OLM" and s["works"][0]["target_ref"] == "anilist:anime:33"
    assert c.get("/api/v1/people/anilist:person:1").status_code == 404


def test_report_without_llm_returns_cited_excerpts(make_client):
    c = make_client()
    r = c.post("/api/v1/reports", json={"entity_ref": "anilist:manga:30002", "depth": "quick",
                                        "spoiler_mode": "safe"})
    assert r.status_code == 201
    rep = r.json()
    assert rep["status"] == "excerpts_only" and rep["ai_generated"] is False
    assert any("AI summaries are unavailable" in w for w in rep["warnings"])
    ids = {e["id"] for e in rep["evidence"]}
    for s in rep["sections"]:
        for p in s["paragraphs"]:
            assert p["citations"] and set(p["citations"]) <= ids
    # spoiler-free: the Wikipedia Plot section must not be part of the evidence at all
    assert not any(e["spoiler_risk"] == "high" for e in rep["evidence"])
    assert "Eclipse" not in r.text
    # metadata comes from reconciled data, each with a source
    assert rep["metadata"]["start_date"]["provider"] == "anilist"
    assert c.get(f"/api/v1/reports/{rep['id']}").json()["id"] == rep["id"]


def test_report_full_spoiler_excerpts_include_plot(make_client):
    c = make_client()
    rep = c.post("/api/v1/reports", json={"entity_ref": "anilist:manga:30002", "depth": "deep",
                                          "spoiler_mode": "full"}).json()
    assert rep["spoiler_label"] == "Contains spoilers"
    assert any(e["spoiler_risk"] == "high" for e in rep["evidence"])
    assert rep["scope_statement"].lower().count("contains spoilers") == 1


def test_report_demo_provider_is_labelled(make_client):
    from animeverse.llm.providers import DemoProvider

    c = make_client(llm=DemoProvider())
    rep = c.post("/api/v1/reports", json={"entity_ref": "anilist:anime:154587"}).json()
    assert rep["status"] == "complete" and rep["demo"] is True and rep["ai_generated"] is False
    assert rep["sections"][0]["paragraphs"][0]["text"].startswith("[DEMO]")


def test_report_validation_and_caching(make_client):
    c = make_client()
    assert c.post("/api/v1/reports", json={"entity_ref": "anilist:person:1"}).status_code == 422
    assert c.post("/api/v1/reports", json={"entity_ref": "anilist:manga:30002", "depth": "huge"}).status_code == 422
    a = c.post("/api/v1/reports", json={"entity_ref": "anilist:manga:30002"}).json()
    b = c.post("/api/v1/reports", json={"entity_ref": "anilist:manga:30002"}).json()
    assert a["id"] == b["id"]  # reused within 24 h
    d = c.post("/api/v1/reports", json={"entity_ref": "anilist:manga:30002", "refresh": True}).json()
    assert d["id"] != a["id"]
    assert c.get("/api/v1/reports/r_doesnotexist").status_code == 404


def test_wikipedia_mcp_down_degrades_gracefully(make_client):
    c = make_client(supervisor=FakeSupervisor(fail=True))
    b = c.get("/api/v1/entities/anilist:manga:30002").json()
    assert b["wikipedia"] is None
    assert any(s["provider"] == "wikipedia" and s["status"] == "error" for s in b["provider_status"])
    src = {s["id"]: s for s in c.get("/api/v1/sources").json()["sources"]}
    assert src["wikipedia"]["state"] == "temporarily_unavailable"
    assert src["anilist"]["state"] == "connected_verified"  # a real (fixture-transport) request succeeded
    assert src["official"]["state"] == "not_implemented"


def test_source_states_and_toggle(make_client):
    c = make_client()
    src = {s["id"]: s for s in c.get("/api/v1/sources").json()["sources"]}
    assert src["anilist"]["state"] == "configured_not_verified"  # nothing fetched yet
    c.get("/api/v1/search", params={"q": "Frieren"})
    src = {s["id"]: s for s in c.get("/api/v1/sources").json()["sources"]}
    assert src["anilist"]["state"] == "connected_verified"
    # Outside live mode the fixture transport answered, so the health detail must say it was simulated.
    assert src["anilist"]["simulated"] is True and src["anilist"]["detail"].startswith("SIMULATED")
    assert src["kitsu"]["state"] == "temporarily_unavailable"
    r = c.patch("/api/v1/sources/mangadex", json={"enabled": False})
    assert r.json()["state"] == "disabled"
    res = c.get("/api/v1/search", params={"q": "Solo Leveling"}).json()
    assert {"provider": "mangadex", "status": "disabled"} in res["provider_status"]
    assert c.patch("/api/v1/sources/nope", json={"enabled": True}).status_code == 404


def test_library_crud_collections_and_clear(make_client):
    c = make_client()
    item = c.post("/api/v1/library", json={"entity_ref": "anilist:manga:30002", "title": "Berserk",
                                           "media_type": "manga", "favorite": True, "list_name": "reading",
                                           "status": "current", "cover_url": "https://evil.example/x.png"}).json()
    assert item["favorite"] is True and item["cover_url"] is None  # non-allow-listed image dropped
    iid = item["id"]
    patched = c.patch(f"/api/v1/library/{iid}", json={"status": "completed", "notes": "Re-read in 2026"}).json()
    assert patched["status"] == "completed" and patched["notes"] == "Re-read in 2026"
    assert c.patch(f"/api/v1/library/{iid}", json={"status": "bogus"}).status_code == 422
    col = c.post("/api/v1/collections", json={"name": "Dark fantasy"}).json()
    assert c.post("/api/v1/collections", json={"name": "Dark fantasy"}).status_code == 409
    assert c.post(f"/api/v1/collections/{col['id']}/items", json={"item_id": iid}).status_code == 201
    lib = c.get("/api/v1/library").json()
    assert lib["collections"][0]["item_ids"] == [iid] and lib["items"][0]["collections"] == [col["id"]]
    assert c.get("/api/v1/library/by-ref", params={"ref": "anilist:manga:30002"}).json()["item"]["id"] == iid
    assert c.delete(f"/api/v1/library/{iid}").status_code == 204
    assert c.delete(f"/api/v1/library/{iid}").status_code == 404
    c.post("/api/v1/library", json={"entity_ref": "anilist:anime:33", "title": "Berserk (1997)"})
    cleared = c.post("/api/v1/library/clear").json()["deleted"]
    assert cleared["library_items"] == 1 and c.get("/api/v1/library").json()["items"] == []


def test_library_persists_across_restart(settings, make_client):
    c1 = make_client()
    c1.post("/api/v1/library", json={"entity_ref": "anilist:manga:118586", "title": "Frieren", "favorite": True})
    c1.__exit__(None, None, None)  # shut the app down (closes the DB)
    c2 = make_client()
    items = c2.get("/api/v1/library").json()["items"]
    assert [i["entity_ref"] for i in items] == ["anilist:manga:118586"]
    assert (settings.data_dir / "animeverse.sqlite3").exists()


def test_mutations_require_client_header_and_same_origin(make_client):
    c = make_client()
    body = {"entity_ref": "anilist:manga:30002", "title": "Berserk"}
    r = c.post("/api/v1/library", json=body, headers={"X-AnimeVerse-Client": ""})
    assert r.status_code == 403 and r.json()["error"]["code"] == "missing_client_header"
    r = c.post("/api/v1/library", json=body, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "origin_not_allowed"
    r = c.post("/api/v1/library", json=body, headers={"Origin": "http://127.0.0.1:5173"})
    assert r.status_code == 201
    r = c.get("/api/v1/health", headers={"Host": "attacker.example"})
    assert r.status_code == 421
    assert c.post("/api/v1/library", content=b"{not json", headers={"Content-Type": "application/json"}
                  ).status_code == 400


def test_cors_only_allows_local_frontend(make_client):
    c = make_client()
    ok = c.options("/api/v1/library", headers={"Origin": "http://127.0.0.1:5173",
                                                "Access-Control-Request-Method": "POST",
                                                "Access-Control-Request-Headers": "content-type,x-animeverse-client"})
    assert ok.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"
    bad = c.options("/api/v1/library", headers={"Origin": "https://evil.example",
                                                 "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers


def test_security_headers_and_unknown_endpoint(make_client):
    c = make_client()
    r = c.get("/api/v1/nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "no-store"
    page = c.get("/some/spa/route")
    assert page.status_code == 200 and "content-security-policy" in page.headers


def test_featured_and_recent(make_client):
    c = make_client()
    f = c.get("/api/v1/featured").json()
    assert f["available"] is True and f["anime"] and f["provider"] == "anilist"
    assert c.get("/api/v1/recent").json()["items"] == []
    c.get("/api/v1/entities/anilist:manga:118586")
    assert c.get("/api/v1/recent").json()["items"][0]["ref"] == "anilist:manga:118586"
