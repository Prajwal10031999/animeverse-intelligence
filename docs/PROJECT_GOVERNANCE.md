# Project Governance

## Authoritative documents
| Document | Role | Change rule |
|---|---|---|
| `PRODUCT_SPEC.md` | What we build; locked decisions | Locked. Change only with a DECISION_LOG entry approved by the maintainer |
| `ARCHITECTURE.md` | How it fits together | Change with a DECISION_LOG entry |
| `DATA_SOURCE_REGISTER.md` | Verified facts about each provider | Update whenever documentation is re-checked; cite the doc URL and date |
| `API_SPEC.md`, `DATABASE_DESIGN.md` | Contracts | Must match code; update in the same change |
| `PROJECT_STATUS.md`, `TEST_RESULTS.md` | Evidence | Only record what actually ran |

## Status vocabulary (never merge these)
`Not started` · `In progress` · `Implemented, not tested` · `Tested and passed` · `Failed` · `Blocked`

Qualifier for network-dependent items: **(offline)** = tested against deterministic fixtures, **(live)** = tested against the real service. A live-dependent criterion is not "Tested and passed" until a live run is recorded.

## Rules
1. Never record a test result that did not run. Paste real command output (or a faithful excerpt) into TEST_RESULTS.md.
2. A connector is "connected and verified" only after a successful live call made by the running app.
3. Fixtures are labelled. Hand-written fixtures modelled on documentation are marked `"_fixture": "synthetic"`; recordings of real responses are marked `"_fixture": "recorded"` with the date.
4. Locked decisions (PRODUCT_SPEC §2) are not changed silently. If the environment forces a deviation, record it in DECISION_LOG with the reason and the reversal path.
5. User data (library, history) is never touched by automated tests: tests use temporary databases.
6. Secrets live only in `.env` (git-ignored). `.env.example` has placeholders only.

## Resuming work in a later session
Read in this order: `PROJECT_STATUS.md` → `DECISION_LOG.md` → `TEST_RESULTS.md` → `TROUBLESHOOTING.md`. Then run `scripts/test.sh` (or `scripts\test.ps1` on Windows) to confirm the last known passing state before changing anything.
