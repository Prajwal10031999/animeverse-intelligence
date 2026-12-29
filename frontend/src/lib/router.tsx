// Minimal History-API router (see DECISION_LOG D-008). Routes are matched in order; ":name" captures a segment.
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type AnchorHTMLAttributes,
  type MouseEvent,
  type ReactNode,
} from "react";

export interface Location {
  path: string;
  search: URLSearchParams;
}

export interface RouteMatch {
  name: string;
  params: Record<string, string>;
}

export const ROUTES: [string, string][] = [
  ["home", "/"],
  ["search", "/search"],
  ["title", "/title/:ref"],
  ["relations", "/title/:ref/relations"],
  ["person", "/people/:ref"],
  ["library", "/library"],
  ["sources", "/sources"],
  ["about", "/about"],
];

export function matchRoute(path: string, routes: [string, string][] = ROUTES): RouteMatch {
  const clean = path.replace(/\/+$/, "") || "/";
  const parts = clean.split("/").filter(Boolean);
  for (const [name, pattern] of routes) {
    const pp = pattern.split("/").filter(Boolean);
    if (pp.length !== parts.length) continue;
    const params: Record<string, string> = {};
    let ok = true;
    for (let i = 0; i < pp.length; i++) {
      if (pp[i].startsWith(":")) {
        try {
          params[pp[i].slice(1)] = decodeURIComponent(parts[i]);
        } catch {
          ok = false;
          break;
        }
      } else if (pp[i] !== parts[i]) {
        ok = false;
        break;
      }
    }
    if (ok) return { name, params };
  }
  return { name: "not_found", params: {} };
}

export const titlePath = (ref: string) => `/title/${encodeURIComponent(ref)}`;
export const personPath = (ref: string) => `/people/${encodeURIComponent(ref)}`;
export const relationsPath = (ref: string) => `/title/${encodeURIComponent(ref)}/relations`;
export const searchPath = (query: string, type = "all") =>
  `/search?q=${encodeURIComponent(query)}${type && type !== "all" ? `&type=${encodeURIComponent(type)}` : ""}`;

interface RouterValue {
  location: Location;
  navigate: (to: string, opts?: { replace?: boolean; scroll?: boolean }) => void;
}

const RouterContext = createContext<RouterValue | null>(null);

function readLocation(): Location {
  return { path: window.location.pathname, search: new URLSearchParams(window.location.search) };
}

export function RouterProvider({ children, initial }: { children: ReactNode; initial?: Location }) {
  const [location, setLocation] = useState<Location>(() => initial ?? readLocation());

  useEffect(() => {
    const onPop = () => setLocation(readLocation());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const navigate = useCallback((to: string, opts: { replace?: boolean; scroll?: boolean } = {}) => {
    if (opts.replace) window.history.replaceState(null, "", to);
    else window.history.pushState(null, "", to);
    setLocation(readLocation());
    if (opts.scroll !== false) window.scrollTo({ top: 0 });
  }, []);

  const value = useMemo(() => ({ location, navigate }), [location, navigate]);
  return <RouterContext.Provider value={value}>{children}</RouterContext.Provider>;
}

export function useRouter(): RouterValue {
  const ctx = useContext(RouterContext);
  if (!ctx) throw new Error("useRouter must be used inside RouterProvider");
  return ctx;
}

/** In-app link: real <a href> (works with middle-click / new tab), client-side navigation on plain click. */
export function Link({
  to,
  children,
  className,
  ...rest
}: { to: string; children: ReactNode; className?: string } & Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href">) {
  const { navigate } = useRouter();
  const onClick = (e: MouseEvent<HTMLAnchorElement>) => {
    rest.onClick?.(e);
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    navigate(to);
  };
  return (
    <a href={to} className={className} {...rest} onClick={onClick}>
      {children}
    </a>
  );
}
