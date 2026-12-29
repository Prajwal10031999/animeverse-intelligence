import { useEffect, useRef, useState } from "react";
import { api } from "./lib/api.ts";
import { THEMES, applyTheme, usePref, type Theme } from "./lib/prefs.ts";
import { Link, matchRoute, useRouter } from "./lib/router.tsx";
import type { Health } from "./lib/types.ts";
import { AboutPage } from "./pages/About.tsx";
import { HomePage } from "./pages/Home.tsx";
import { LibraryPage } from "./pages/Library.tsx";
import { NotFoundPage } from "./pages/NotFound.tsx";
import { PersonPage } from "./pages/Person.tsx";
import { RelationsPage } from "./pages/Relations.tsx";
import { SearchPage } from "./pages/Search.tsx";
import { SourcesPage } from "./pages/Sources.tsx";
import { TitlePage } from "./pages/Title.tsx";

const NAV: { to: string; label: string; match: string[] }[] = [
  { to: "/", label: "Search", match: ["home", "search"] },
  { to: "/library", label: "Library", match: ["library"] },
  { to: "/sources", label: "Sources", match: ["sources"] },
  { to: "/about", label: "About", match: ["about"] },
];

const THEME_LABEL: Record<Theme, string> = { system: "Auto", light: "Light", dark: "Dark" };

export function App() {
  const { location } = useRouter();
  const route = matchRoute(location.path);
  const [theme, setTheme] = usePref<Theme>("theme", THEMES, "system");
  const [health, setHealth] = useState<Health | null>(null);
  const [offline, setOffline] = useState(false);
  const mainRef = useRef<HTMLElement>(null);

  useEffect(() => applyTheme(theme), [theme]);

  useEffect(() => {
    let alive = true;
    const ping = () =>
      api
        .health()
        .then((h) => {
          if (!alive) return;
          setHealth(h);
          setOffline(false);
        })
        .catch(() => alive && setOffline(true));
    ping();
    const t = window.setInterval(ping, 30000);
    return () => {
      alive = false;
      window.clearInterval(t);
    };
  }, []);

  // Move focus to the page heading after client-side navigation (screen readers announce the new page).
  // Not on the first load, so keyboard users still reach the skip link first.
  const firstPath = useRef(true);
  useEffect(() => {
    if (firstPath.current) {
      firstPath.current = false;
      return;
    }
    const h1 = mainRef.current?.querySelector("h1");
    if (h1 instanceof HTMLElement) {
      h1.setAttribute("tabindex", "-1");
      h1.focus({ preventScroll: true });
    }
  }, [location.path]);

  const nextTheme = () => setTheme(THEMES[(THEMES.indexOf(theme) + 1) % THEMES.length]);

  let page;
  switch (route.name) {
    case "home":
      page = <HomePage />;
      break;
    case "search":
      page = <SearchPage />;
      break;
    case "title":
      page = <TitlePage refId={route.params.ref} />;
      break;
    case "relations":
      page = <RelationsPage refId={route.params.ref} />;
      break;
    case "person":
      page = <PersonPage refId={route.params.ref} />;
      break;
    case "library":
      page = <LibraryPage />;
      break;
    case "sources":
      page = <SourcesPage />;
      break;
    case "about":
      page = <AboutPage />;
      break;
    default:
      page = <NotFoundPage />;
  }

  return (
    <>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="masthead">
        <div className="page masthead__inner">
          <Link to="/" className="wordmark" aria-label="AnimeVerse Intelligence home">
            <span className="wordmark__spine" aria-hidden="true" />
            <span className="wordmark__name">AnimeVerse</span>
            <span className="wordmark__sub">Intelligence</span>
          </Link>
          <nav className="mainnav" aria-label="Main">
            <ul>
              {NAV.map((n) => (
                <li key={n.to}>
                  <Link
                    to={n.to}
                    className="mainnav__link"
                    aria-current={n.match.includes(route.name) ? "page" : undefined}
                  >
                    {n.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
          <button
            type="button"
            className="btn btn--quiet theme-toggle"
            onClick={nextTheme}
            aria-label={`Colour theme: ${THEME_LABEL[theme]}. Change theme`}
            title="Change colour theme"
          >
            <span className={`theme-toggle__icon theme-toggle__icon--${theme}`} aria-hidden="true" />
            {THEME_LABEL[theme]}
          </button>
        </div>
      </header>

      {offline && (
        <div className="banner banner--error" role="alert">
          <div className="page">
            <strong>Server not reachable.</strong> The AnimeVerse backend stopped responding. Start it again with{" "}
            <code>scripts\run.ps1</code>; this page reconnects automatically.
          </div>
        </div>
      )}
      {health && health.mode !== "live" && (
        <div className="banner banner--sample" role="note">
          <div className="page">
            <strong>Sample data mode.</strong> Every provider answer on screen is a synthetic test fixture, not real
            research data.
          </div>
        </div>
      )}

      <main id="main" ref={mainRef} className="main">
        {page}
      </main>

      <footer className="footer">
        <div className="page footer__inner">
          <p className="small">
            AnimeVerse Intelligence is an unofficial research tool. Metadata comes from AniList, MyAnimeList (via
            Jikan), Kitsu, MangaDex and Wikipedia, and every value links to the record it came from.
          </p>
          <p className="xsmall muted">
            {health ? (
              <>
                v{health.version} · {health.mode === "live" ? "live sources" : `${health.mode} mode`} · AI:{" "}
                {health.llm.available ? `${health.llm.provider}${health.llm.model ? ` (${health.llm.model})` : ""}` : "not configured"}
              </>
            ) : (
              "Connecting…"
            )}{" "}
            · <Link to="/about">Data sources &amp; privacy</Link>
          </p>
        </div>
      </footer>
    </>
  );
}
