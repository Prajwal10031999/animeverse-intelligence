// Unit tests for pure helpers and the API client (node:test via tsx).
import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError, api, request, setFetch } from "../../src/lib/api.ts";
import {
  formatFuzzyDate,
  formatScore,
  relationLabel,
  roleRank,
  safeHref,
  statusLabel,
  truncate,
} from "../../src/lib/format.ts";
import { readPref, writePref } from "../../src/lib/prefs.ts";
import { matchRoute, searchPath, titlePath } from "../../src/lib/router.tsx";

test("formatFuzzyDate keeps partial dates partial and never invents values", () => {
  assert.equal(formatFuzzyDate("1989-08-25"), "25 Aug 1989");
  assert.equal(formatFuzzyDate("1997-10"), "Oct 1997");
  assert.equal(formatFuzzyDate("2016"), "2016");
  assert.equal(formatFuzzyDate(null), null);
  assert.equal(formatFuzzyDate(""), null);
  assert.equal(formatFuzzyDate("not a date"), "not a date");
});

test("scores, statuses and relations get readable labels", () => {
  assert.equal(formatScore(8.5, 10), "8.5 / 10");
  assert.equal(formatScore(80, 100), "80 / 100");
  assert.equal(statusLabel("NOT_YET_RELEASED"), "Announced");
  assert.equal(statusLabel(null), "Status unknown");
  assert.equal(relationLabel("SIDE_STORY"), "Side story");
  assert.equal(relationLabel("NEW_THING"), "New thing");
});

test("original creators rank before directors before music", () => {
  assert.ok(roleRank("Original Creator") < roleRank("Director"));
  assert.ok(roleRank("Director") < roleRank("Music"));
  assert.ok(roleRank("Music") < roleRank("Key Animation"));
});

test("safeHref only allows http(s)", () => {
  assert.equal(safeHref("https://anilist.co/anime/33"), "https://anilist.co/anime/33");
  assert.equal(safeHref("javascript:alert(1)"), null);
  assert.equal(safeHref("data:text/html,x"), null);
  assert.equal(safeHref("not a url"), null);
  assert.equal(safeHref(null), null);
});

test("truncate cuts on a word boundary", () => {
  assert.equal(truncate("short", 10), "short");
  const t = truncate("one two three four five six seven", 15);
  assert.ok(t.endsWith("…") && t.length <= 16, t);
});

test("router matches every page and decodes references", () => {
  assert.deepEqual(matchRoute("/"), { name: "home", params: {} });
  assert.deepEqual(matchRoute("/title/anilist%3Amanga%3A30002"), {
    name: "title",
    params: { ref: "anilist:manga:30002" },
  });
  assert.equal(matchRoute("/title/x/relations").name, "relations");
  assert.equal(matchRoute("/people/anilist%3Aperson%3A1").name, "person");
  assert.equal(matchRoute("/library/").name, "library");
  assert.equal(matchRoute("/nope/at/all").name, "not_found");
  assert.equal(matchRoute("/title/%E0%A4%A").name, "not_found"); // malformed escape
  assert.equal(titlePath("anilist:anime:33"), "/title/anilist%3Aanime%3A33");
  assert.equal(searchPath("Re:Zero", "anime"), "/search?q=Re%3AZero&type=anime");
  assert.equal(searchPath("x"), "/search?q=x");
});

test("preferences survive missing or throwing storage", () => {
  assert.equal(readPref("depth", ["quick", "deep"] as const, "quick"), "quick"); // no localStorage in node
  writePref("depth", "deep"); // must not throw
});

function fakeFetch(status: number, body: unknown, seen: { url?: string; init?: RequestInit }[] = []) {
  return async (url: string, init?: RequestInit) => {
    seen.push({ url, init });
    return new Response(body === undefined ? null : JSON.stringify(body), { status });
  };
}

test("API client sends the CSRF header on mutations only", async () => {
  const seen: { url?: string; init?: RequestInit }[] = [];
  setFetch(fakeFetch(200, { ok: true }, seen));
  await api.health();
  await api.addToLibrary({ entity_ref: "anilist:anime:33", title: "Berserk" });
  const get = seen[0].init!.headers as Record<string, string>;
  const post = seen[1].init!.headers as Record<string, string>;
  assert.equal(seen[0].url, "/api/v1/health");
  assert.equal(get["X-AnimeVerse-Client"], undefined);
  assert.equal(post["X-AnimeVerse-Client"], "web");
  assert.equal(post["Content-Type"], "application/json");
});

test("API client maps backend errors and network failures", async () => {
  setFetch(fakeFetch(404, { error: { code: "not_found", message: "Entity not found" } }));
  await assert.rejects(api.entity("anilist:anime:1"), (e: unknown) => {
    assert.ok(e instanceof ApiError);
    assert.equal(e.status, 404);
    assert.equal(e.code, "not_found");
    assert.equal(e.message, "Entity not found");
    return true;
  });
  setFetch(fakeFetch(502, "garbage"));
  await assert.rejects(request("/x"), (e: unknown) => e instanceof ApiError && e.code === "http_error");
  setFetch(async () => {
    throw new TypeError("Failed to fetch");
  });
  await assert.rejects(api.health(), (e: unknown) => e instanceof ApiError && e.isNetwork);
  setFetch(fakeFetch(204, undefined));
  assert.equal(await api.deleteLibrary(3), undefined);
});

test("search encodes the query and can skip history recording", async () => {
  const seen: { url?: string }[] = [];
  setFetch(fakeFetch(200, { results: [] }, seen));
  await api.search("Frieren: Beyond Journey's End", "manga", { record: false, limit: 5 });
  assert.equal(seen[0].url, "/api/v1/search?q=Frieren%3A%20Beyond%20Journey's%20End&type=manga&limit=5&record=0");
  await api.entity("anilist:anime:33");
  assert.equal(seen[1].url, "/api/v1/entities/anilist%3Aanime%3A33");
});
