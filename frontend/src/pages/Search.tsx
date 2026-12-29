import { useEffect } from "react";
import { PersonCard, WorkCard } from "../components/ResultCard.tsx";
import { SearchBar } from "../components/SearchBar.tsx";
import { EmptyState, ErrorState, Loading, Notice, ProviderStatusRow, Skeleton } from "../components/States.tsx";
import { api } from "../lib/api.ts";
import { filterLabel } from "../lib/format.ts";
import { useRouter } from "../lib/router.tsx";
import type { PersonResult, WorkResult } from "../lib/types.ts";
import { useAsync } from "../lib/useAsync.ts";

export function SearchPage() {
  const { location } = useRouter();
  const q = (location.search.get("q") ?? "").trim();
  const type = location.search.get("type") ?? "all";
  const res = useAsync(() => (q ? api.search(q, type) : Promise.resolve(null)), [q, type]);

  useEffect(() => {
    document.title = q ? `${q} — search · AnimeVerse` : "Search · AnimeVerse";
  }, [q]);

  const data = res.data;
  const works = (data?.results ?? []).filter((r): r is WorkResult => "media_type" in r);
  const people = (data?.results ?? []).filter((r): r is PersonResult => !("media_type" in r));

  return (
    <div className="page search-page">
      <h1 className="visually-hidden">Search results{q ? ` for ${q}` : ""}</h1>
      <SearchBar initialQuery={q} initialType={type} size="md" />

      {!q ? (
        <EmptyState title="Type a title, character, creator or studio">
          <p>You do not need to know whether it started as a manga, a web novel or an anime.</p>
        </EmptyState>
      ) : res.loading ? (
        <div className="results" aria-busy="true">
          <Loading
            label={`Searching AniList, MyAnimeList, Kitsu and MangaDex for “${q}”…`}
            slowHint="One source is slow. It gets about 10 seconds, then results from the others are shown without it."
          />
          <Skeleton cover lines={3} />
          <Skeleton cover lines={3} />
          <Skeleton cover lines={3} />
        </div>
      ) : res.error ? (
        <ErrorState error={res.error} onRetry={res.reload} />
      ) : data ? (
        <div className="results">
          <div className="results__head">
            <p className="results__count" role="status">
              {data.results.length === 0
                ? "No matches"
                : `${data.results.length} match${data.results.length === 1 ? "" : "es"}`}{" "}
              for <strong>“{data.query}”</strong>
              {data.filter !== "all" && <> in {filterLabel(data.filter)}</>}
              <span className="muted xsmall"> · {data.took_ms} ms</span>
            </p>
            <ProviderStatusRow statuses={data.provider_status} />
          </div>

          {data.ambiguous && data.results.length > 1 && (
            <Notice tone="info" title="Several works match — pick the one you mean">
              <p>{data.ambiguity_note}</p>
            </Notice>
          )}

          {data.results.length === 0 ? (
            <EmptyState title="Nothing matched">
              <p>
                Try the original-language or romanised title, check the spelling, or switch the filter to{" "}
                <strong>All</strong>.
              </p>
            </EmptyState>
          ) : (
            <>
              {works.length > 0 && (
                <ul className="results__list">
                  {works.map((r) => (
                    <li key={r.ref}>
                      <WorkCard r={r} />
                    </li>
                  ))}
                </ul>
              )}
              {people.length > 0 && (
                <ul className="results__list">
                  {people.map((r) => (
                    <li key={r.ref}>
                      <PersonCard r={r} />
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </div>
      ) : null}
    </div>
  );
}
