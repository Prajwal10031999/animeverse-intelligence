import { useEffect } from "react";
import { ProvenanceKey } from "../components/Provenance.tsx";
import { Link } from "../lib/router.tsx";

export function AboutPage() {
  useEffect(() => {
    document.title = "About, data sources & privacy · AnimeVerse";
  }, []);
  return (
    <div className="page prose">
      <h1>About AnimeVerse Intelligence</h1>
      <p>
        AnimeVerse is a local research assistant for anime, manga, manhwa, manhua, webtoons and novels. It looks a
        title up in several public databases, keeps the original work and each adaptation as separate entries, and
        shows which source supplied every fact. It is an information tool: it does not stream, host or download
        episodes or chapters.
      </p>

      <h2>How to read a page</h2>
      <ProvenanceKey />
      <ul>
        <li>
          <strong>From a source</strong>: the value came from the named database; the mark links to the exact record.
        </li>
        <li>
          <strong>AI analysis</strong>: text written by a language model from the cited evidence. Each paragraph lists
          the evidence it relies on (E1, E2…). It is never used as the source of dates, credits or counts.
        </li>
        <li>
          <strong>Unknown</strong>: no connected source reports the value, so nothing is guessed.
        </li>
        <li>
          <strong>Sources disagree</strong>: open it to see each source&apos;s value and which one is shown and why.
        </li>
      </ul>

      <h2>Data sources</h2>
      <dl className="legend">
        <div>
          <dt>AniList</dt>
          <dd>Public GraphQL API. Main source for anime and manga metadata, staff, studios, characters and relations.</dd>
        </div>
        <div>
          <dt>MyAnimeList via Jikan</dt>
          <dd>Jikan is an unofficial, independently run API that reads MyAnimeList. It is not the official MyAnimeList API.</dd>
        </div>
        <div>
          <dt>Kitsu</dt>
          <dd>Public JSON:API; adds titles, dates and counts as a cross-check.</dd>
        </div>
        <div>
          <dt>MangaDex</dt>
          <dd>Public API used for manga/manhwa metadata only. No chapter pages are fetched, stored or shown, and no MangaDex images are displayed.</dd>
        </div>
        <div>
          <dt>Wikipedia</dt>
          <dd>
            Fetched through AnimeVerse&apos;s own read-only Wikipedia MCP server. Article text is available under CC BY-SA
            4.0. Wikipedia is treated as an encyclopedic source, not the final authority.
          </dd>
        </div>
      </dl>
      <p>
        AnimeVerse is not affiliated with any of these services. Current connection status is on the{" "}
        <Link to="/sources">Sources</Link> page.
      </p>

      <h2>Spoilers</h2>
      <p>
        Spoiler-free reports use a dedicated instruction and leave out spoiler-flagged tags and plot sections.
        Full-spoiler reports are labelled, sit behind a “Show” button, and say which work or adaptation they cover.
        Provider synopses are reproduced as published and can occasionally mention later events.
      </p>

      <h2>Privacy</h2>
      <ul>
        <li>The app runs on this computer and only listens on 127.0.0.1, so other devices cannot reach it.</li>
        <li>
          Your library, notes, collections and search history live in <code>data\animeverse.sqlite3</code> and are never
          sent to a data provider. Clear them under <Link to="/library">Library → Your data</Link>.
        </li>
        <li>
          Data providers receive only the titles you search for. If you enable the Anthropic provider, the evidence for a
          report (source excerpts, not your library) is sent to Anthropic to write the summary.
        </li>
        <li>API keys stay in the local <code>.env</code> file and are never shown in the browser.</li>
      </ul>
    </div>
  );
}
