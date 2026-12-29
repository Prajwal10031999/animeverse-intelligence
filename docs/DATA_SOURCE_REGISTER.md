# Data Source Register

Documentation checked on **2026-10-14** with web tools (the development environment itself had no internet; see DECISION_LOG D-003). "Live status" is filled in only from recorded live runs (`TEST_RESULTS.md`).

| Source | Mechanism | Auth | Documented limits | Usage policy highlights | Implemented | Live status |
|---|---|---|---|---|---|---|
| Wikipedia (MediaWiki Action API) | Our MCP server → `https://{lang}.wikipedia.org/w/api.php` | None | No fixed read limit; send requests serially; descriptive User-Agent required | Content CC BY-SA 4.0: attribute and link to the article | Yes (MCP) | See TEST_RESULTS |
| AniList | Direct GraphQL, `POST https://graphql.anilist.co` | None for public data | 90 req/min (30 when degraded); burst limiter; 429 → `Retry-After` | Free for non-commercial / < $150/mo revenue; **no hoarding or mass collection**; **not to be used as a backup or data store**; list/tracker services that compete need permission | Yes | See TEST_RESULTS |
| Jikan v4 | Direct REST, `https://api.jikan.moe/v4` | None | 3 req/s, 60 req/min; responses cached 24 h upstream | **Unofficial** MyAnimeList API, "not affiliated with MyAnimeList.net"; respect MAL ToS; MIT-licensed software | Yes | See TEST_RESULTS |
| Kitsu | Direct JSON:API, `https://kitsu.io/api/edge` | None for most public GETs (R18 hidden) | Not documented; `page[limit]` max 20 | Kitsu Terms of Service (https://kitsu.io/terms); page is JS-rendered and could not be read by our tools | Yes | See TEST_RESULTS |
| MangaDex | Direct REST, `https://api.mangadex.org` | None for reads | ~5 req/s per IP; 429 then temporary ban; `limit` ≤ 100; `offset+limit` ≤ 10 000 | Must send a real User-Agent, no `Via` header; **must credit MangaDex**; no revenue ads; **no image hot-linking** (we do not display MangaDex covers) | Yes (metadata only) | See TEST_RESULTS |
| Official studio/publisher sites | Extension point | — | — | Only permitted public pages/feeds; no scraping | No (status "not implemented") | — |
| Anthropic Messages API | `POST https://api.anthropic.com/v1/messages`, header `anthropic-version: 2023-06-01` | User's `ANTHROPIC_API_KEY` | Account-based | Paid. Optional. Never required | Yes | Not verified (no key) |
| Ollama | `POST http://127.0.0.1:11434/api/chat`, `GET /api/tags` | None (local) | Local hardware | Free, local | Yes | Not verified (not installed in build env) |

## Field coverage by provider

| Field | AniList | Jikan | Kitsu | MangaDex | Wikipedia |
|---|---|---|---|---|---|
| Titles (romaji/english/native/synonyms) | ✔ | ✔ (`titles[]`) | ✔ (`titles`, `abbreviatedTitles`) | ✔ (`title`, `altTitles`) | page title only |
| Format / type | ✔ `format` | ✔ `type` | ✔ `subtype` | — (manga only) | — |
| Country / original language | ✔ `countryOfOrigin` | via type (Manhwa/Manhua) | via `subtype` | ✔ `originalLanguage` | — |
| Status | ✔ | ✔ | ✔ | ✔ | — |
| Start / end dates | ✔ | ✔ `aired`/`published` | ✔ | year only | prose only |
| Episodes / chapters / volumes | ✔ | ✔ | ✔ | `lastChapter`/`lastVolume` (often blank) | — |
| Synopsis | ✔ (HTML, stripped) | ✔ | ✔ | ✔ multilingual | ✔ article text |
| Genres / tags | ✔ | ✔ | via `categories` (not requested in v1) | ✔ tags | categories |
| Staff / authors | ✔ with roles | ✔ `authors`, `/staff` | relationships (not requested in v1) | author / artist | — |
| Studios | ✔ (`isAnimationStudio`) | ✔ `studios`, `producers` | — | — | — |
| Relations / adaptations | ✔ `relations` (ADAPTATION, SOURCE, SEQUEL…) | ✔ `/relations` | `mediaRelationships` (not requested in v1) | manga→manga only | links (not used as relationships) |
| Characters | ✔ | ✔ `/characters` | — | — | — |
| Scores / popularity | ✔ `averageScore`, `popularity` | ✔ `score`, `scored_by`, `members` | ✔ `averageRating` | — | — |
| Cross-provider IDs | `idMal` | — | `mappings` (include) | `links.al`, `links.mal`, `links.kt` | — |
| Cover image | ✔ `s4.anilist.co` | ✔ `cdn.myanimelist.net` | ✔ `media.kitsu.*` | ✘ (hot-linking forbidden) | page image (people) |

## Field-specific source priority (reconciliation policy)

| Field | Priority (highest first) | Rationale |
|---|---|---|
| Titles, native title | AniList → MangaDex → Jikan → Kitsu | AniList & MangaDex keep native scripts consistently |
| Format, country | AniList → Jikan → Kitsu → MangaDex | Structured enums |
| Status, dates | AniList → Jikan → Kitsu → MangaDex | Structured fuzzy dates |
| Episode/chapter/volume counts | AniList → Jikan → Kitsu → MangaDex | Counts are frequently null for ongoing works; nulls never override values |
| Staff & studio credits | AniList → Jikan | Role-tagged |
| Synopsis | Shown per source (not merged) | Different editorial voices; all cited |
| Scores | Shown per source with scale (never averaged) | Different user bases |
| Encyclopaedic context, plot | Wikipedia | Used as encyclopaedic source, not authority for metadata |

Unknown stays unknown. Conflicts are recorded on the observation and shown in the UI.

## Rate-limit configuration used (conservative)
| Provider | Client limit | Cache TTL |
|---|---|---|
| AniList | 1 req / 0.75 s (≤ 80/min) | 6 h |
| Jikan | 1 req / 0.4 s and ≤ 55/min | 24 h |
| Kitsu | 1 req / 0.5 s | 12 h |
| MangaDex | 1 req / 0.25 s | 6 h |
| Wikipedia | serial, 1 req / 0.2 s | 24 h |

## Verification sources
- https://www.mediawiki.org/wiki/API:Etiquette , https://www.mediawiki.org/wiki/Extension:TextExtracts , https://www.mediawiki.org/wiki/Extension:Disambiguator
- https://docs.anilist.co/guide/rate-limiting , https://docs.anilist.co/guide/graphql/ , https://docs.anilist.co/guide/terms-of-use
- https://github.com/jikan-me/jikan-rest , Jikan OpenAPI document (`storage/api-docs/api-docs.json`)
- https://hummingbird-me.github.io/api-docs/
- https://api.mangadex.org/docs/2-limitations/ , https://api.mangadex.org/docs/ , https://api.mangadex.org/docs/3-enumerations/
- https://pypi.org/project/mcp/
- https://platform.claude.com/docs/en/models/overview
- https://github.com/ollama/ollama/blob/main/docs/api.md
