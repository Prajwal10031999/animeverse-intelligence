// End-to-end browser tests (Playwright + Chromium) against the REAL backend in sample-data mode.
// The backend's outbound provider calls are answered by synthetic fixtures (Kitsu simulated as down), so the
// tests are deterministic and need no internet. Every run uses a fresh temporary data folder.
//
//   npm run build            (or: node scripts/build-offline.mjs)
//   npm run test:e2e         env: ANIMEVERSE_PYTHON = python with backend deps (default: ../backend/.venv python)
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { after, before, describe, test } from "node:test";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const repo = resolve(root, "..");
const require = createRequire(join(root, "package.json"));
const { chromium } = require("playwright");

const win = process.platform === "win32";
const venvPy = join(repo, "backend", ".venv", win ? "Scripts\\python.exe" : "bin/python");
const PY = process.env.ANIMEVERSE_PYTHON || (existsSync(venvPy) ? venvPy : win ? "python" : "python3");
const PORT = Number(process.env.ANIMEVERSE_E2E_PORT || 8799);
const BASE = `http://127.0.0.1:${PORT}`;
const dataDir = mkdtempSync(join(tmpdir(), "animeverse-e2e-"));

let server;
let browser;

async function startServer(extra = []) {
  const p = spawn(PY, [join(repo, "backend/tests/fixtures/serve_fixture.py"), "--port", String(PORT), "--data-dir", dataDir, ...extra], {
    stdio: ["ignore", "ignore", "pipe"],
  });
  let log = "";
  p.stderr.on("data", (d) => (log += d));
  for (let i = 0; i < 80; i++) {
    try {
      const r = await fetch(`${BASE}/api/v1/health`);
      if (r.ok) return p;
    } catch {
      /* not up yet */
    }
    if (p.exitCode !== null) throw new Error(`fixture server exited:\n${log}`);
    await new Promise((r) => setTimeout(r, 250));
  }
  p.kill();
  throw new Error(`fixture server did not start:\n${log}`);
}

async function stopServer(p) {
  if (!p || p.exitCode !== null) return;
  const done = new Promise((r) => p.once("exit", r));
  p.kill();
  await done;
}

async function page(opts = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, ...opts });
  const p = await ctx.newPage();
  p.errors = [];
  p.on("pageerror", (e) => p.errors.push(e.message));
  // Cover images come from provider CDNs; block them so tests never touch the network.
  await p.route(/^https?:\/\/(?!127\.0\.0\.1)/, (r) => r.abort());
  return p;
}

before(async () => {
  assert.ok(existsSync(join(root, "dist/index.html")), "Build the frontend first (npm run build)");
  server = await startServer();
  // Optional: use an already-installed Chromium instead of the one `npx playwright install chromium` downloads.
  const executablePath = process.env.ANIMEVERSE_CHROMIUM_PATH || undefined;
  browser = await chromium.launch({ executablePath });
});

after(async () => {
  await browser?.close();
  await stopServer(server);
  rmSync(dataDir, { recursive: true, force: true });
});

describe("AnimeVerse end-to-end (sample data)", () => {
  test("E2E-01 search for an anime title and open the correct entity", async () => {
    const p = await page();
    await p.goto(BASE + "/");
    await assert.doesNotReject(p.getByRole("heading", { level: 1, name: /Look up any anime/ }).waitFor());
    await p.getByRole("combobox").fill("Frieren");
    await p.locator(".hero__lede").click(); // close suggestions so the filter chips are reachable
    await p.locator("label.filter", { hasText: /^Anime$/ }).click();
    assert.equal(await p.getByRole("radio", { name: "Anime", exact: true }).isChecked(), true);
    await p.getByRole("button", { name: "Search", exact: true }).click();
    await p.waitForURL(/\/search\?q=Frieren&type=anime/);
    const card = p.getByRole("article").filter({ hasText: "Anime (TV)" }).first();
    await card.getByRole("link").first().click();
    await p.waitForURL(/\/title\/anilist%3Aanime%3A/);
    await p.locator(".title-hero__title").waitFor();
    assert.match(await p.locator("h1").innerText(), /Frieren/);
    assert.match(await p.locator(".title-hero").innerText(), /Anime \(TV\)/);
    assert.deepEqual(p.errors, []);
  });

  test("E2E-02 manga and its anime adaptations are related but distinct entities", async () => {
    const p = await page();
    await p.goto(BASE + "/title/anilist%3Amanga%3A30002?tab=adaptations");
    await p.getByRole("tab", { name: /Adaptations/ }).waitFor();
    assert.equal(await p.getByRole("tab", { name: /Adaptations/ }).getAttribute("aria-selected"), "true");
    const rows = p.locator(".table tbody tr");
    assert.equal(await rows.count(), 2);
    assert.match(await rows.nth(0).innerText(), /Adaptation\s+Berserk/);
    // the anime credits its own studio; the manga page lists the author, not the anime studio
    await p.getByRole("tab", { name: /Creators/ }).click();
    const creators = await p.getByRole("tabpanel").innerText();
    assert.match(creators, /Kentaro Miura/);
    assert.doesNotMatch(creators, /OLM/);
    await p.goto(BASE + "/title/anilist%3Aanime%3A33?tab=creators");
    const animeCredits = await p.getByRole("tabpanel").innerText();
    assert.match(animeCredits, /OLM/);
    assert.match(animeCredits, /Naohito Takahashi/);
    // relationship explorer keeps them in separate lanes
    await p.goto(BASE + "/title/anilist%3Amanga%3A30002/relations");
    await p.locator(".lane--anime").waitFor();
    assert.equal(await p.locator(".lane--print .node").count(), 1);
    assert.equal(await p.locator(".lane--anime .node").count(), 2);
  });

  test("E2E-03 ambiguous title shows a selection list instead of auto-picking", async () => {
    const p = await page();
    await p.goto(BASE + "/search?q=Berserk");
    await p.getByText("Several works match").waitFor();
    assert.ok((await p.locator(".rcard").count()) >= 3);
    const text = await p.locator(".results").innerText();
    assert.match(text, /1989/);
    assert.match(text, /1997/);
    assert.match(text, /2016/);
    assert.equal(new URL(p.url()).pathname, "/search");
  });

  test("E2E-04 quick spoiler-free report with citations", async () => {
    const p = await page();
    await p.goto(BASE + "/title/anilist%3Amanga%3A30002?tab=story");
    await p.locator(".report").waitFor({ timeout: 15000 });
    const r = await p.locator(".report").innerText();
    assert.match(r, /Spoiler-free/);
    assert.match(r, /Demo output/); // sample mode uses the labelled demo provider, never an AI mark
    assert.equal(await p.locator(".report .pv--ai").count(), 0);
    const cite = p.locator(".cite").first();
    const target = await cite.getAttribute("href");
    assert.match(target, /^#ev-E\d+$/);
    assert.equal(await p.locator(target).count(), 1);
  });

  test("E2E-05 deep full-spoiler report requires an explicit reveal and is labelled", async () => {
    const p = await page();
    await p.goto(BASE + "/title/anilist%3Amanga%3A30002?tab=story");
    await p.getByRole("radio", { name: "Deep dive" }).click();
    await p.getByRole("radio", { name: "Full spoilers" }).click();
    await p.getByRole("button", { name: /Show the full-spoiler report/ }).waitFor();
    assert.equal(await p.locator(".report").count(), 0, "spoilers must not render before the reveal");
    await p.getByRole("button", { name: /Show the full-spoiler report/ }).click();
    await p.locator(".report--spoilers").waitFor({ timeout: 15000 });
    assert.match(await p.locator(".spoiler-flag--full").innerText(), /spoiler/i);
    // spoiler preference persists into the next title, still gated
    await p.goto(BASE + "/title/anilist%3Aanime%3A33?tab=story");
    await p.getByRole("button", { name: /Show the full-spoiler report/ }).waitFor();
  });

  test("E2E-06 conflicting and unavailable source data are shown honestly", async () => {
    const p = await page();
    await p.goto(BASE + "/title/anilist%3Aanime%3A33?tab=sources");
    await p.getByText("Where sources disagree").waitFor();
    const panel = await p.getByRole("tabpanel").innerText();
    assert.match(panel, /Sources disagree/);
    assert.match(panel, /Kitsu/);
    // Kitsu is down in sample mode: reported in one line (failed, or skipped during its cool-down), never hidden.
    assert.match(await p.locator(".outage-line").innerText(), /Kitsu (could not be reached|was skipped)/);
    await p.getByText("What each source says").first().click();
    assert.match(await p.locator(".fact__obs").first().innerText(), /MyAnimeList/);
  });

  test("E2E-07 source links and evidence are real, external and safe", async () => {
    const p = await page();
    await p.goto(BASE + "/title/anilist%3Aanime%3A33");
    await p.locator(".facts").waitFor();
    const links = p.locator("a.pv--source");
    assert.ok((await links.count()) > 3);
    for (const a of await links.all()) {
      const href = await a.getAttribute("href");
      assert.match(href, /^https:\/\/(anilist\.co|myanimelist\.net|en\.wikipedia\.org|kitsu|mangadex)/);
      assert.equal(await a.getAttribute("rel"), "noopener noreferrer");
      assert.equal(await a.getAttribute("target"), "_blank");
    }
    assert.match(await p.locator(".fact", { hasText: "Country of origin" }).innerText(), /Japan/);
  });

  test("E2E-08/09 save to library, restart the server, data persists", async () => {
    const p = await page();
    await p.goto(BASE + "/title/anilist%3Amanga%3A30002");
    await p.getByRole("button", { name: /Add to favourites/ }).click();
    await p.getByRole("button", { name: "Favourite", exact: false, pressed: true }).waitFor();
    await p.getByRole("button", { name: /Add to reading list/ }).click();
    await p.getByRole("button", { name: /On your reading list/ }).waitFor();
    await p.getByLabel("Personal notes").fill("Re-read the Golden Age arc");
    await p.getByRole("button", { name: "Save note" }).click();
    await p.getByText("Saved").waitFor();

    await stopServer(server);
    server = await startServer();

    await p.goto(BASE + "/library");
    await p.getByRole("heading", { name: "Berserk", level: 3 }).waitFor();
    const lib = await p.locator(".liblist").innerText();
    assert.match(lib, /Re-read the Golden Age arc/);
    assert.match(lib, /Reading list/);
    await p.getByLabel("New collection name").fill("Dark fantasy");
    await p.getByRole("button", { name: "Create" }).click();
    const box = p.getByRole("checkbox", { name: "Dark fantasy" });
    await box.click(); // controlled input: becomes checked once the server confirms
    await p.waitForFunction(() => document.querySelector(".libitem__cols input")?.checked === true);
    await p.getByRole("button", { name: "Dark fantasy" }).click();
    assert.equal(await p.locator(".libitem").count(), 1);
    // two-step clear: first click only arms
    await p.getByRole("button", { name: "Clear search history" }).click();
    await p.getByRole("button", { name: "Yes, clear history" }).click();
    await p.getByText("Search history cleared.").waitFor();
  });

  test("E2E-10 degraded mode: Wikipedia MCP down and Kitsu down, app still works", async () => {
    await stopServer(server);
    server = await startServer(["--wikipedia-down"]);
    try {
      const p = await page();
      await p.goto(BASE + "/title/anilist%3Amanga%3A30002?tab=sources");
      await p.getByText(/No Wikipedia article was matched/).waitFor();
      assert.match(await p.locator("h1").innerText(), /Berserk/);
      await p.goto(BASE + "/sources");
      const wiki = p.locator(".srccard", { hasText: "Wikipedia" });
      await wiki.waitFor();
      assert.match(await wiki.innerText(), /Temporarily unavailable|Configured, not yet verified/);
    } finally {
      await stopServer(server);
      server = await startServer();
    }
  });

  test("E2E-11 no credentials or secrets reach the browser", async () => {
    const bundle = readdirSync(join(root, "dist/assets"))
      .filter((f) => f.endsWith(".js"))
      .map((f) => readFileSync(join(root, "dist/assets", f), "utf8"))
      .join("\n");
    assert.doesNotMatch(bundle, /sk-ant-[a-z0-9]/i);
    assert.doesNotMatch(bundle, /ANTHROPIC_API_KEY/);
    const health = await (await fetch(`${BASE}/api/v1/health`)).text();
    assert.doesNotMatch(health, /api_key"\s*:\s*"[^"]/);
    // mutating requests from another origin or without the client header are refused
    const r = await fetch(`${BASE}/api/v1/library/clear`, { method: "POST" });
    assert.equal(r.status, 403);
    const r2 = await fetch(`${BASE}/api/v1/library/clear`, {
      method: "POST",
      headers: { "X-AnimeVerse-Client": "web", Origin: "https://evil.example" },
    });
    assert.equal(r2.status, 403);
  });

  test("E2E-12 Wikipedia MCP tools are visible through the app's MCP client", async () => {
    const p = await page();
    await p.goto(BASE + "/sources");
    const wiki = p.locator(".srccard", { hasText: "Wikipedia" });
    await wiki.waitFor();
    // In sample mode a simulated supervisor reports the tool list; the real stdio protocol test is
    // backend/tests/integration/test_mcp_connection.py and mcp_servers/wikipedia/tests/test_stdio_protocol.py.
    assert.match(await wiki.innerText(), /search_wikipedia/);
    assert.match(await wiki.innerText(), /SIMULATED/);
  });

  test("E2E-13 sample mode banner, keyboard navigation and accessible tabs", async () => {
    const p = await page();
    await p.goto(BASE + "/title/anilist%3Aanime%3A33");
    assert.match(await p.locator(".banner--sample").innerText(), /Sample data mode/);
    await p.keyboard.press("Tab");
    assert.equal(await p.evaluate(() => document.activeElement?.textContent), "Skip to content");
    const tab = p.getByRole("tab", { name: "Overview" });
    await tab.focus();
    await p.keyboard.press("ArrowRight");
    assert.equal(await p.getByRole("tab", { name: "Story" }).getAttribute("aria-selected"), "true");
    assert.match(p.url(), /tab=story/);
    await p.keyboard.press("End");
    assert.equal(await p.getByRole("tab", { name: /Sources/ }).getAttribute("aria-selected"), "true");
  });

  test("E2E-14 responsive: no horizontal scrolling on a phone, nav reachable", async () => {
    const p = await page({ viewport: { width: 375, height: 800 } });
    for (const path of ["/", "/search?q=Berserk", "/title/anilist%3Amanga%3A30002", "/library", "/sources", "/about", "/title/anilist%3Amanga%3A30002/relations"]) {
      await p.goto(BASE + path);
      await p.waitForLoadState("networkidle");
      const overflow = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      assert.ok(overflow <= 0, `${path} overflows by ${overflow}px`);
    }
    await p.getByRole("link", { name: "Library" }).click();
    await p.waitForURL(/\/library$/);
  });

  test("E2E-15 not-found, invalid reference and offline server states", async () => {
    const p = await page();
    await p.goto(BASE + "/no/such/page");
    assert.match(await p.locator("h1").innerText(), /Page not found/);
    await p.goto(BASE + "/title/not-a-ref");
    await p.getByRole("alert").waitFor();
    assert.match(await p.getByRole("alert").innerText(), /valid record|Invalid reference/i);
    await p.goto(BASE + "/search?q=zzzz-no-such-title");
    await p.getByText("Nothing matched").waitFor();
    // backend unreachable: the UI says so instead of failing silently
    const p3 = await page();
    await p3.goto(BASE + "/");
    await p3.route("**/api/v1/**", (r) => r.abort());
    await p3.getByRole("combobox").fill("Berserk");
    await p3.keyboard.press("Enter");
    await p3.getByText(/not responding|not reachable/i).first().waitFor();
  });
});
