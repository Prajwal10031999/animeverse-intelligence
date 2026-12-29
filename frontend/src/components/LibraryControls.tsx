import { useEffect, useState } from "react";
import { api, type ApiError } from "../lib/api.ts";
import { LIST_LABELS, PROGRESS_LABELS } from "../lib/format.ts";
import type { EntityBundle, LibraryItem } from "../lib/types.ts";

/** Save / favourite / track a title in the local library (SQLite on this computer). */
export function LibraryControls({ bundle }: { bundle: EntityBundle }) {
  const [item, setItem] = useState<LibraryItem | null>(bundle.library);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notes, setNotes] = useState(bundle.library?.notes ?? "");
  const [savedNote, setSavedNote] = useState(false);
  const listName = bundle.media_type === "anime" ? "watching" : "reading";
  const listLabel = LIST_LABELS[listName];

  useEffect(() => {
    setItem(bundle.library);
    setNotes(bundle.library?.notes ?? "");
  }, [bundle.ref, bundle.library]);

  const run = async (fn: () => Promise<LibraryItem | void>) => {
    setBusy(true);
    setError(null);
    try {
      const r = await fn();
      return r;
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const ensure = async (extra: Partial<LibraryItem>) =>
    run(async () => {
      const r = item
        ? await api.patchLibrary(item.id, extra as never)
        : await api.addToLibrary({
            entity_ref: bundle.ref,
            title: bundle.titles.preferred,
            content_type: bundle.content_type,
            media_type: bundle.media_type,
            cover_url: bundle.cover_url,
            ...(extra as object),
          });
      setItem(r);
      return r;
    });

  const remove = () =>
    run(async () => {
      if (!item) return;
      await api.deleteLibrary(item.id);
      setItem(null);
      setNotes("");
    });

  return (
    <div className="libctl" aria-label="Your library">
      <div className="libctl__row">
        <button
          type="button"
          className={`btn ${item?.favorite ? "btn--on" : "btn--ghost"}`}
          aria-pressed={!!item?.favorite}
          disabled={busy}
          onClick={() => ensure({ favorite: !item?.favorite })}
        >
          <span aria-hidden="true">{item?.favorite ? "★" : "☆"}</span> {item?.favorite ? "Favourite" : "Add to favourites"}
        </button>
        <button
          type="button"
          className={`btn ${item?.list_name ? "btn--on" : "btn--ghost"}`}
          aria-pressed={!!item?.list_name}
          disabled={busy}
          onClick={() =>
            item?.list_name
              ? ensure({ list_name: "none" as never })
              : ensure({ list_name: listName, status: item?.status ?? "planned" })
          }
        >
          {item?.list_name ? `On your ${listLabel.toLowerCase()}` : `Add to ${listLabel.toLowerCase()}`}
        </button>
        {item && (
          <label className="libctl__status">
            <span className="small">Progress</span>
            <select
              value={item.status ?? ""}
              disabled={busy}
              onChange={(e) => ensure({ status: (e.target.value || "none") as never })}
            >
              <option value="">Not set</option>
              {Object.entries(PROGRESS_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {item && (
        <form
          className="libctl__notes"
          onSubmit={async (e) => {
            e.preventDefault();
            const r = await ensure({ notes });
            if (r) {
              setSavedNote(true);
              window.setTimeout(() => setSavedNote(false), 2000);
            }
          }}
        >
          <label htmlFor={`notes-${bundle.entity_id}`} className="small">
            Personal notes
          </label>
          <textarea
            id={`notes-${bundle.entity_id}`}
            rows={2}
            maxLength={4000}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Only stored on this computer"
          />
          <div className="libctl__row">
            <button type="submit" className="btn btn--ghost small" disabled={busy}>
              Save note
            </button>
            {savedNote && (
              <span className="small ok-text" role="status">
                Saved
              </span>
            )}
            <button type="button" className="btn btn--quiet small libctl__remove" disabled={busy} onClick={remove}>
              Remove from library
            </button>
          </div>
        </form>
      )}
      {error && (
        <p className="small error-text" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
