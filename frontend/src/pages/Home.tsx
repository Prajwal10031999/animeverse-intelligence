import { useEffect } from "react";
import { Cover } from "../components/Cover.tsx";
import { SummaryControls } from "../components/ReportPanel.tsx";
import { SearchBar } from "../components/SearchBar.tsx";
import { EmptyState, Skeleton } from "../components/States.tsx";
import { api } from "../lib/api.ts";
import { formatTimestamp } from "../lib/format.ts";
import { Link, searchPath, titlePath } from "../lib/router.tsx";
import { useAsync } from "../lib/useAsync.ts";
import type { FeaturedItem } from "../lib/types.ts";

const EXAMPLES = ["Berserk", "Solo Leveling", "Frieren", "Omniscient Reader's Viewpoint", "The Beginning After the End", "Attack on Titan"];

function Shelf({ items, label }: { items: FeaturedItem[]; label: string }) {
  return (
    <ul className="shelf" aria-label={label}>
      {items.map((it) => (
        <li key={it.ref} className="shelf__item">
          <Link to={titlePath(it.ref)} className="shelf__link">
            <Cover src={it.cover_url} title={it.title} size="md" label={it.content_label} />
            <span className="shelf__title">{it.title}</span>
            <span className="shelf__meta xsmall muted">{[it.content_label, it.year].filter(Boolean).join(" · ")}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function HomePage() {
  const featured = useAsync(() => api.featured(), []);
  const recent = useAsync(() => api.recent(), []);
  // The hero's cover wall uses real trending covers from AniList; without them the hero stays plain.
  const covers = featured.data?.available
    ? [...featured.data.anime, ...featured.data.manga].filter((f) => f.cover_url)
    : [];
  // Repeat covers to fill a 6 x 4 wall when AniList returns fewer than 24 (it is decoration only).
  const wall = covers.length >= 6 ? Array.from({ length: 24 }, (_, i) => ({ ...covers[i % covers.length], key: i })) : [];

  useEffect(() => {
    document.title = "AnimeVerse Intelligence";
  }, []);

  return (
    <>
      <section className={`hero${wall.length >= 6 ? " hero--wall" : ""}`}>
        {wall.length >= 6 && (
          <div className="hero__wall" aria-hidden="true">
            {wall.map((it) => (
              <img key={it.key} src={it.cover_url!} alt="" loading="eager" decoding="async" referrerPolicy="no-referrer" />
            ))}
          </div>
        )}
        <div className="page hero__inner">
          <h1 className="hero__title">Look up any anime, manga or manhwa and see where every fact comes from.</h1>
          <p className="hero__lede">
            AnimeVerse checks AniList, MyAnimeList, Kitsu, MangaDex and Wikipedia at once, keeps the original work
            apart from each adaptation, and links every detail to its source.
          </p>
          <SearchBar size="lg" autoFocus />
          <div className="hero__examples small">
            <span className="muted">Try</span>
            {EXAMPLES.map((e) => (
              <Link key={e} to={searchPath(e)} className="hero__example">
                {e}
              </Link>
            ))}
          </div>
        </div>
      </section>

      <div className="page home__body">
        <section className="home__prefs" aria-labelledby="prefs-h">
          <h2 id="prefs-h" className="section-title">
            Default report style
          </h2>
          <p className="small muted">Applies to every title page. You can switch on each page too.</p>
          <SummaryControls />
        </section>

        <section aria-labelledby="recent-h" className="home__section">
          <h2 id="recent-h" className="section-title">
            Recently viewed
          </h2>
          {recent.loading ? (
            <Skeleton lines={2} />
          ) : recent.data && recent.data.items.length > 0 ? (
            <ul className="recent">
              {recent.data.items.map((r) => (
                <li key={r.ref}>
                  <Link to={titlePath(r.ref)} className="recent__item">
                    <Cover src={r.cover_url} title={r.title} size="sm" />
                    <span>
                      <span className="recent__title">{r.title}</span>
                      <span className="xsmall muted">Viewed {formatTimestamp(r.viewed_at)}</span>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted small">Titles you open will appear here. They are stored only on this computer.</p>
          )}
        </section>

        <section aria-labelledby="trend-h" className="home__section">
          <h2 id="trend-h" className="section-title">
            Trending now <span className="section-title__src">from AniList</span>
          </h2>
          {featured.loading ? (
            <div className="shelf-skeleton">
              <Skeleton cover lines={1} />
              <Skeleton cover lines={1} />
              <Skeleton cover lines={1} />
            </div>
          ) : featured.data?.available ? (
            <>
              <h3 className="shelf__heading">Anime</h3>
              <Shelf items={featured.data.anime} label="Trending anime" />
              <h3 className="shelf__heading">Manga, manhwa &amp; manhua</h3>
              <Shelf items={featured.data.manga} label="Trending manga" />
            </>
          ) : (
            <EmptyState title="Trending titles are unavailable">
              <p>{featured.data?.note ?? featured.error?.message ?? "AniList did not answer."}</p>
              <p className="small muted">Search still works with the other sources.</p>
            </EmptyState>
          )}
        </section>
      </div>
    </>
  );
}
