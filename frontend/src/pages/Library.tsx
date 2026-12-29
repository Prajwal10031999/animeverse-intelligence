import { useEffect, useState, type FormEvent } from "react";
import { Cover } from "../components/Cover.tsx";
import { Segmented } from "../components/Segmented.tsx";
import { EmptyState, ErrorState, Skeleton } from "../components/States.tsx";
import { api, type ApiError } from "../lib/api.ts";
import { LIST_LABELS, PROGRESS_LABELS, formatTimestamp } from "../lib/format.ts";
import { Link, titlePath } from "../lib/router.tsx";
import type { Collection, LibraryItem } from "../lib/types.ts";
import { useAsync } from "../lib/useAsync.ts";

type View = "all" | "favorites" | "reading" | "watching";

/** Two-step destructive button: first click arms, second confirms (no browser dialogs). */
export function ConfirmButton({ label, confirmLabel, onConfirm }: { label: string; confirmLabel: string; onConfirm: () => Promise<void> | void }) {
  const [armed, setArmed] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!armed) return;
    const t = window.setTimeout(() => setArmed(false), 6000);
    return () => window.clearTimeout(t);
  }, [armed]);
  return armed ? (
    <span className="confirm">
      <button
        type="button"
        className="btn btn--danger small"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          try {
            await onConfirm();
          } finally {
            setBusy(false);
            setArmed(false);
          }
        }}
      >
        {confirmLabel}
      </button>
      <button type="button" className="btn btn--quiet small" onClick={() => setArmed(false)}>
        Cancel
      </button>
    </span>
  ) : (
    <button type="button" className="btn btn--ghost small" onClick={() => setArmed(true)}>
      {label}
    </button>
  );
}

function ItemRow({
  item,
  collections,
  onChange,
  onRemove,
  onToggleCollection,
}: {
  item: LibraryItem;
  collections: Collection[];
  onChange: (patch: Partial<Record<"favorite" | "list_name" | "status" | "notes", unknown>>) => Promise<void>;
  onRemove: () => Promise<void>;
  onToggleCollection: (cid: number, on: boolean) => Promise<void>;
}) {
  const [notes, setNotes] = useState(item.notes);
  const [editing, setEditing] = useState(false);
  return (
    <li className="libitem">
      <Link to={titlePath(item.entity_ref)} tabIndex={-1} aria-hidden="true">
        <Cover src={item.cover_url} title={item.title} size="sm" />
      </Link>
      <div className="libitem__body">
        <h3 className="libitem__title">
          <Link to={titlePath(item.entity_ref)}>{item.title}</Link>
        </h3>
        <p className="xsmall muted">
          {[item.media_type === "anime" ? "Anime" : item.media_type ? "Print / web" : null, item.list_name ? LIST_LABELS[item.list_name] : null, `added ${formatTimestamp(item.created_at)}`]
            .filter(Boolean)
            .join(" · ")}
        </p>
        <div className="libitem__controls">
          <button
            type="button"
            className={`btn small ${item.favorite ? "btn--on" : "btn--ghost"}`}
            aria-pressed={item.favorite}
            onClick={() => onChange({ favorite: !item.favorite })}
          >
            <span aria-hidden="true">{item.favorite ? "★" : "☆"}</span> Favourite
          </button>
          <label className="small">
            <span className="visually-hidden">List for {item.title}</span>
            <select value={item.list_name ?? "none"} onChange={(e) => onChange({ list_name: e.target.value })}>
              <option value="none">No list</option>
              <option value="reading">Reading list</option>
              <option value="watching">Watchlist</option>
            </select>
          </label>
          <label className="small">
            <span className="visually-hidden">Progress for {item.title}</span>
            <select value={item.status ?? "none"} onChange={(e) => onChange({ status: e.target.value })}>
              <option value="none">Progress not set</option>
              {Object.entries(PROGRESS_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <button type="button" className="btn btn--quiet small" onClick={onRemove}>
            Remove
          </button>
        </div>
        {collections.length > 0 && (
          <fieldset className="libitem__cols">
            <legend className="xsmall muted">Collections</legend>
            {collections.map((c) => (
              <label key={c.id} className="xsmall">
                <input type="checkbox" checked={item.collections.includes(c.id)} onChange={(e) => onToggleCollection(c.id, e.target.checked)} /> {c.name}
              </label>
            ))}
          </fieldset>
        )}
        {editing ? (
          <form
            className="libitem__notes"
            onSubmit={async (e) => {
              e.preventDefault();
              await onChange({ notes });
              setEditing(false);
            }}
          >
            <label className="visually-hidden" htmlFor={`n-${item.id}`}>
              Notes for {item.title}
            </label>
            <textarea id={`n-${item.id}`} rows={2} maxLength={4000} value={notes} onChange={(e) => setNotes(e.target.value)} />
            <button type="submit" className="btn btn--ghost small">
              Save note
            </button>
          </form>
        ) : (
          <p className="small libitem__note">
            {item.notes ? item.notes : <span className="muted">No notes.</span>}{" "}
            <button type="button" className="linklike xsmall" onClick={() => setEditing(true)}>
              {item.notes ? "Edit" : "Add a note"}
            </button>
          </p>
        )}
      </div>
    </li>
  );
}

export function LibraryPage() {
  const lib = useAsync(() => api.library(), []);
  const [view, setView] = useState<View>("all");
  const [progress, setProgress] = useState<string>("any");
  const [collection, setCollection] = useState<number | null>(null);
  const [newCol, setNewCol] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    document.title = "Your library · AnimeVerse";
  }, []);

  const act = async (fn: () => Promise<unknown>, done?: string) => {
    setErr(null);
    try {
      await fn();
      if (done) setMsg(done);
      lib.reload();
    } catch (e) {
      setErr((e as ApiError).message);
    }
  };

  const items = lib.data?.items ?? [];
  const cols = lib.data?.collections ?? [];
  const shown = items.filter(
    (i) =>
      (view === "all" || (view === "favorites" ? i.favorite : i.list_name === view)) &&
      (progress === "any" || i.status === progress) &&
      (collection === null || i.collections.includes(collection)),
  );

  const createCollection = (e: FormEvent) => {
    e.preventDefault();
    const name = newCol.trim();
    if (!name) return;
    act(() => api.createCollection(name), `Collection “${name}” created.`).then(() => setNewCol(""));
  };

  return (
    <div className="page library-page">
      <h1>Your library</h1>
      <p className="muted">
        Favourites, lists, progress, notes and collections are saved in a database file on this computer. Nothing here
        is sent to any data provider.
      </p>
      {msg && (
        <p className="small ok-text" role="status">
          {msg}
        </p>
      )}
      {err && (
        <p className="small error-text" role="alert">
          {err}
        </p>
      )}

      {lib.loading && !lib.data ? (
        <Skeleton lines={4} cover />
      ) : lib.error ? (
        <ErrorState error={lib.error} onRetry={lib.reload} />
      ) : (
        <div className="library-grid">
          <div>
            <div className="library-filters">
              <Segmented
                label="Show"
                value={view}
                onChange={setView}
                options={[
                  { value: "all", label: `All (${items.length})` },
                  { value: "favorites", label: `Favourites (${items.filter((i) => i.favorite).length})` },
                  { value: "reading", label: `Reading (${items.filter((i) => i.list_name === "reading").length})` },
                  { value: "watching", label: `Watchlist (${items.filter((i) => i.list_name === "watching").length})` },
                ]}
              />
              <label className="small">
                Progress{" "}
                <select value={progress} onChange={(e) => setProgress(e.target.value)}>
                  <option value="any">Any</option>
                  {Object.entries(PROGRESS_LABELS).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              {collection !== null && (
                <button type="button" className="btn btn--quiet small" onClick={() => setCollection(null)}>
                  Showing collection “{cols.find((c) => c.id === collection)?.name}” — show all
                </button>
              )}
            </div>
            {items.length === 0 ? (
              <EmptyState title="Your library is empty" action={<Link to="/">Search for a title</Link>}>
                <p>Open any title and use “Add to favourites” or “Add to reading list / watchlist”.</p>
              </EmptyState>
            ) : shown.length === 0 ? (
              <p className="muted">Nothing matches these filters.</p>
            ) : (
              <ul className="liblist">
                {shown.map((i) => (
                  <ItemRow
                    key={`${i.id}-${i.updated_at}`}
                    item={i}
                    collections={cols}
                    onChange={(patch) => act(() => api.patchLibrary(i.id, patch as never))}
                    onRemove={() => act(() => api.deleteLibrary(i.id), `Removed “${i.title}”.`)}
                    onToggleCollection={(cid, on) => act(() => (on ? api.addToCollection(cid, i.id) : api.removeFromCollection(cid, i.id)))}
                  />
                ))}
              </ul>
            )}
          </div>

          <aside className="library-side">
            <section aria-labelledby="col-h" className="panel">
              <h2 id="col-h" className="section-title">
                Collections
              </h2>
              {cols.length === 0 && <p className="small muted">Group titles your own way, e.g. “Dark fantasy” or “To recommend”.</p>}
              <ul className="collist">
                {cols.map((c) => (
                  <li key={c.id}>
                    <button type="button" className="linklike" aria-pressed={collection === c.id} onClick={() => setCollection(collection === c.id ? null : c.id)}>
                      {c.name}
                    </button>{" "}
                    <span className="xsmall muted">{c.item_ids.length} title{c.item_ids.length === 1 ? "" : "s"}</span>{" "}
                    <ConfirmButton label="Delete" confirmLabel="Delete collection" onConfirm={() => act(() => api.deleteCollection(c.id), `Deleted “${c.name}”.`)} />
                  </li>
                ))}
              </ul>
              <form onSubmit={createCollection} className="inline-form">
                <label htmlFor="newcol" className="visually-hidden">
                  New collection name
                </label>
                <input id="newcol" value={newCol} maxLength={80} onChange={(e) => setNewCol(e.target.value)} placeholder="New collection name" />
                <button type="submit" className="btn btn--ghost small">
                  Create
                </button>
              </form>
            </section>

            <section aria-labelledby="data-h" className="panel">
              <h2 id="data-h" className="section-title">
                Your data
              </h2>
              <ul className="data-actions">
                <li>
                  <ConfirmButton label="Clear search history" confirmLabel="Yes, clear history" onConfirm={() => act(() => api.clearHistory(), "Search history cleared.")} />
                </li>
                <li>
                  <ConfirmButton label="Clear cached source data" confirmLabel="Yes, clear cache" onConfirm={() => act(() => api.clearCache(), "Cached source responses cleared.")} />
                </li>
                <li>
                  <ConfirmButton
                    label="Delete library, collections and history"
                    confirmLabel="Yes, delete everything"
                    onConfirm={() => act(() => api.clearLibrary(), "Library deleted.")}
                  />
                </li>
              </ul>
              <p className="xsmall muted">
                Everything is stored in <code>data\animeverse.sqlite3</code>. Deleting that file removes all of it.
              </p>
            </section>
          </aside>
        </div>
      )}
    </div>
  );
}
