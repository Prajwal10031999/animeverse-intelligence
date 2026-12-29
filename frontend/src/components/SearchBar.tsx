import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { api } from "../lib/api.ts";
import { FILTERS } from "../lib/format.ts";
import { searchPath, titlePath, personPath, useRouter } from "../lib/router.tsx";

interface Suggestion {
  key: string;
  label: string;
  hint: string;
  to: string;
}

/** Universal search box: combobox with recent searches and live title suggestions (debounced, not recorded
 *  in history). Enter runs a full search; arrow keys move through suggestions. */
export function SearchBar({
  initialQuery = "",
  initialType = "all",
  size = "lg",
  autoFocus = false,
  showFilters = true,
}: {
  initialQuery?: string;
  initialType?: string;
  size?: "lg" | "md";
  autoFocus?: boolean;
  showFilters?: boolean;
}) {
  const { navigate } = useRouter();
  const [query, setQuery] = useState(initialQuery);
  const [type, setType] = useState(initialType);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [history, setHistory] = useState<{ query: string; filter: string }[]>([]);
  const [live, setLive] = useState<Suggestion[]>([]);
  const [liveState, setLiveState] = useState<"idle" | "loading" | "error">("idle");
  const listId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => setQuery(initialQuery), [initialQuery]);
  useEffect(() => setType(initialType), [initialType]);

  useEffect(() => {
    if (!open) return;
    api
      .history()
      .then((h) => setHistory(h.history.slice(0, 6)))
      .catch(() => setHistory([]));
  }, [open]);

  // Live suggestions: wait for a pause in typing, never record these lookups as search history.
  useEffect(() => {
    const q = query.trim();
    if (q.length < 3 || !open) {
      setLive([]);
      setLiveState("idle");
      return;
    }
    let alive = true;
    setLiveState("loading");
    const t = window.setTimeout(() => {
      api
        .search(q, type, { record: false, limit: 6, fast: true })
        .then((r) => {
          if (!alive) return;
          setLive(
            r.results.slice(0, 5).map((x) => {
              const isWork = "media_type" in x;
              return {
                key: x.ref,
                label: x.title,
                hint: isWork
                  ? [x.content_label, x.year].filter(Boolean).join(" · ")
                  : x.kind === "studio"
                    ? "Studio"
                    : x.kind === "character"
                      ? "Character"
                      : "Person",
                to: isWork ? titlePath(x.ref) : personPath(x.ref),
              };
            }),
          );
          setLiveState("idle");
        })
        .catch(() => alive && setLiveState("error"));
    }, 350);
    return () => {
      alive = false;
      window.clearTimeout(t);
    };
  }, [query, type, open]);

  // Close when focus leaves the whole widget.
  useEffect(() => {
    const onDoc = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, []);

  const recent: Suggestion[] = query.trim()
    ? []
    : history.map((h) => ({
        key: `h:${h.query}:${h.filter}`,
        label: h.query,
        hint:
          h.filter === "all"
            ? "Recent search"
            : `Recent · ${FILTERS.find((f) => f.id === h.filter)?.label ?? h.filter}`,
        to: searchPath(h.query, h.filter),
      }));
  const items = query.trim() ? live : recent;

  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    const q = query.trim();
    if (!q) {
      inputRef.current?.focus();
      return;
    }
    setOpen(false);
    navigate(searchPath(q, type));
  };

  const go = (s: Suggestion) => {
    setOpen(false);
    navigate(s.to);
  };

  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setOpen(true);
      setActive((a) => Math.min(items.length - 1, a + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => Math.max(-1, a - 1));
    } else if (e.key === "Escape") {
      setOpen(false);
      setActive(-1);
    } else if (e.key === "Enter" && open && active >= 0 && items[active]) {
      e.preventDefault();
      go(items[active]);
    }
  };

  const showList = open && (items.length > 0 || (query.trim().length >= 3 && liveState !== "idle"));

  return (
    <div className={`searchbar searchbar--${size}`} ref={boxRef}>
      <div className="searchbar__box">
        <form role="search" onSubmit={submit} className="searchbar__form">
          <label htmlFor={`${listId}-input`} className="visually-hidden">
            Search titles, characters, creators or studios
          </label>
          <span className="searchbar__icon" aria-hidden="true" />
          <input
            id={`${listId}-input`}
            ref={inputRef}
            className="searchbar__input"
            type="search"
            value={query}
            maxLength={200}
            autoComplete="off"
            spellCheck={false}
            autoFocus={autoFocus}
            placeholder="Berserk, Solo Leveling, Kentaro Miura, MAPPA…"
            role="combobox"
            aria-expanded={showList}
            aria-controls={`${listId}-list`}
            aria-autocomplete="list"
            aria-activedescendant={active >= 0 && items[active] ? `${listId}-opt-${active}` : undefined}
            onChange={(e) => {
              setQuery(e.target.value);
              setOpen(true);
              setActive(-1);
            }}
            onClick={() => setOpen(true)}
            onKeyDown={onKey}
          />
          <button type="submit" className="btn btn--primary searchbar__submit">
            Search
          </button>
        </form>
        {showList && (
          <ul className="suggest" id={`${listId}-list`} role="listbox" aria-label="Suggestions">
            {items.map((s, i) => (
              <li
                key={s.key}
                id={`${listId}-opt-${i}`}
                role="option"
                aria-selected={i === active}
                className={`suggest__item${i === active ? " is-active" : ""}`}
                onMouseDown={(e) => {
                  e.preventDefault();
                  go(s);
                }}
                onMouseEnter={() => setActive(i)}
              >
                <span className="suggest__label">{s.label}</span>
                <span className="suggest__hint">{s.hint}</span>
              </li>
            ))}
            {query.trim().length >= 3 && liveState === "loading" && items.length === 0 && (
              <li className="suggest__status" role="presentation">
                Looking up titles…
              </li>
            )}
            {liveState === "error" && (
              <li className="suggest__status" role="presentation">
                Suggestions unavailable — press Enter to search.
              </li>
            )}
          </ul>
        )}
      </div>
      {showFilters && (
        <fieldset className="filters">
          <legend className="visually-hidden">Content type</legend>
          {FILTERS.map((f) => (
            <label key={f.id} className={`filter${type === f.id ? " is-on" : ""}`}>
              <input
                type="radio"
                name={`${listId}-type`}
                value={f.id}
                checked={type === f.id}
                onChange={() => setType(f.id)}
              />
              {f.label}
            </label>
          ))}
        </fieldset>
      )}
    </div>
  );
}
