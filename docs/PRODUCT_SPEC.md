# AnimeVerse Intelligence — Product Specification

Status: **Approved baseline (v1.0, 2026-10-14)**. Changes follow `PROJECT_GOVERNANCE.md`.

## 1. Purpose

AnimeVerse Intelligence is a local-first research assistant and encyclopedia for anime, manga, manhwa, manhua, webtoons, light novels and web novels. A user types a title, character, creator or studio. The app searches several public data sources, identifies the correct work, reconciles conflicting metadata and produces a readable report in which every important fact can be traced back to its source.

It is an information product. It never streams, downloads or redistributes episodes, chapters or pages.

## 2. Locked product decisions

| Area | Decision |
|---|---|
| Name | AnimeVerse Intelligence |
| Frontend | React + TypeScript (built with Vite on the user's machine) |
| Backend | Python, separate API layer and agent-orchestration layer |
| MCP | Our own read-only Wikipedia MCP server (Python, official MCP SDK, stdio) |
| Sources | Several public, free sources from day one (Wikipedia, AniList, Jikan, Kitsu, MangaDex) |
| Summary depth | Quick overview / Deep dive |
| Spoilers | Spoiler-free / Full spoilers |
| Deployment | Local-first. No cloud deployment in v1 |
| Database | SQLite (cache, evidence, reports, personal library) |
| Packages | `uv` for Python, `npm` + `package-lock.json` for JavaScript |
| Credentials | Never hard-coded. App runs without any paid key |

## 3. Users and journeys

**Primary user:** a fan or researcher who wants accurate, source-backed information without wading through wikis.

| # | Journey | Outcome |
|---|---|---|
| J1 | Search "Berserk" with filter *All* | Sees the manga and the separate anime adaptations as distinct, labelled results |
| J2 | Search an ambiguous title ("Monster", "Naruto") | Gets a selection screen with enough metadata (type, year, format, origin) to choose |
| J3 | Open a title | Overview, story, timeline, characters, staff, adaptations, related works, counts, reception, sources |
| J4 | Generate a report | Chooses quick/deep and spoiler-free/full; gets a cited report or an honest "AI unavailable" excerpts view |
| J5 | Open a creator, studio or character | Reusable entity page with credits and source links |
| J6 | Save to library | Favorites, reading list, watchlist, status, notes, custom collections. Persists across restarts |
| J7 | Check source health | Sees which providers are verified, unavailable, disabled or not implemented |
| J8 | Provider outage | App keeps working with the remaining sources and says what is missing |

## 4. Functional requirements

### 4.1 Search
- Universal search box, suggestions from recent searches, filter chips: All, Anime, Manga, Manhwa, Manhua, Webtoon, Light Novel, Web Novel, Character, Person, Studio.
- Results show cover, preferred title, original-language title, alternative titles, entity type, year, status, short description (spoiler-safe source synopsis only, truncated) and source badges.
- Results from different providers that are the same work (proven by cross-provider IDs) are merged into one card.
- Ambiguity: if several distinct works score closely, the UI shows "Several works match" and never auto-picks.

### 4.2 Title detail page
Tabs: Overview · Story · Timeline · Characters · Staff & Studios · Adaptations · Related · Episodes/Chapters · Reception · Sources.
- Every metadata field shows its source. Conflicts between sources are shown, not hidden.
- "Verified metadata", "AI-generated analysis" and "Not available" are visually distinct (icon + label, not colour alone).
- Last-checked timestamp for fetched data.

### 4.3 Reports
- Depth: **quick** (premise, setting, protagonist, genre/themes) or **deep** (worldbuilding, factions, progression, arcs, themes, adaptation differences when evidenced).
- Spoilers: **safe** (dedicated spoiler-safe instructions, only premise-level evidence, post-generation spoiler screen) or **full** (explicit label, scope statement, no invented events).
- Reports are validated against a schema. Every citation must point at evidence actually retrieved. Invalid output is repaired once or rejected.
- No LLM configured → report endpoint returns source excerpts with citations and states that AI summaries are unavailable.
- Demo provider (opt-in) labels its output "DEMO — not AI research".

### 4.4 Entity pages
Person (author, artist, director, voice actor), Studio/organization, Character. Show biography/description where a source provides it, known works, credits and source links. Wikipedia biographies are shown only when the article text mentions at least one of the person's known works (disambiguation check).

### 4.5 Personal library (local only)
Favorites, reading list, watchlist; status planned/current/completed/on-hold/dropped; notes; custom collections; search history; buttons to clear history and all library data.

### 4.6 Sources & settings
Source health page with the six states: connected and verified, configured but not verified, temporarily unavailable, missing credentials, disabled, not implemented. Users can enable/disable providers. LLM provider status shown.

## 5. Non-functional requirements
- Runs on Windows 10/11 with PowerShell; also Linux/macOS.
- Backend bound to `127.0.0.1` only.
- One provider failing never crashes a request.
- Respect each provider's documented rate limits; cache responses.
- Accessible: semantic HTML, keyboard navigation, visible focus, alt text, status not by colour alone, reduced-motion support.
- Dark and light themes; responsive (mobile, tablet, desktop).

## 6. Non-goals (v1)
- Cloud deployment, user accounts, multi-user sync.
- Streaming, reading, downloading or hot-linking chapter/episode content.
- Scraping arbitrary websites. Official studio/publisher sources are an extension point only (status "not implemented").
- Vector databases, multi-agent frameworks, paid search APIs.
- Writing to any third-party account (e.g. AniList list sync).

## 7. Acceptance criteria
Each criterion is tracked in `PROJECT_STATUS.md` with an evidence-backed status, and evidence is recorded in `TEST_RESULTS.md`. A criterion that could not be exercised (for example, live network calls) is marked **Blocked/Unverified**, never Passed.
