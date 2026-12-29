import { useEffect, useState, type ReactNode } from "react";
import type { ApiError } from "../lib/api.ts";
import { providerName } from "../lib/format.ts";
import type { ProviderStatus } from "../lib/types.ts";

export function Skeleton({ lines = 3, cover = false }: { lines?: number; cover?: boolean }) {
  return (
    <div className="skeleton" aria-hidden="true">
      {cover && <div className="skeleton__cover" />}
      <div className="skeleton__lines">
        {Array.from({ length: lines }, (_, i) => (
          <div key={i} className="skeleton__line" style={{ width: `${92 - i * 14}%` }} />
        ))}
      </div>
    </div>
  );
}

/** Loading line that counts seconds once a wait gets noticeable, so a slow source never looks like a freeze. */
export function Loading({ label, slowHint }: { label: string; slowHint?: string }) {
  const seconds = useElapsed();
  return (
    <div className="loading" role="status" aria-live="polite">
      <span className="loading__dots" aria-hidden="true">
        <span />
        <span />
        <span />
      </span>
      <span>
        {label}
        {seconds >= 3 && <span className="loading__time"> {seconds} s</span>}
        {seconds >= 6 && slowHint && <span className="loading__hint">{slowHint}</span>}
      </span>
    </div>
  );
}

export function useElapsed(): number {
  const [s, setS] = useState(0);
  useEffect(() => {
    const t = window.setInterval(() => setS((x) => x + 1), 1000);
    return () => window.clearInterval(t);
  }, []);
  return s;
}

const ERROR_HELP: Record<string, string> = {
  network: "Start the app again with Start AnimeVerse.cmd, then retry.",
  timeout: "Slow sources are skipped automatically for a minute or two, so a retry is usually faster.",
  not_found: "The source no longer has this record, or the link is wrong.",
  source_disabled: "Turn the source back on under Sources, then retry.",
  invalid_reference: "The address does not point to a valid record.",
  invalid_request: "Check what you typed and try again.",
};

export function ErrorState({ error, onRetry, title }: { error: ApiError; onRetry?: () => void; title?: string }) {
  const heading =
    title ?? (error.isNetwork ? "The AnimeVerse server is not responding" : error.status === 404 ? "Not found" : "Something failed");
  return (
    <div className="notice notice--error" role="alert">
      <h2 className="notice__title">{heading}</h2>
      <p>{error.message}</p>
      {ERROR_HELP[error.code] && <p className="muted small">{ERROR_HELP[error.code]}</p>}
      {onRetry && (
        <button type="button" className="btn btn--ghost" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="empty">
      <div className="empty__tone" aria-hidden="true" />
      <h2 className="empty__title">{title}</h2>
      {children && <div className="empty__body">{children}</div>}
      {action}
    </div>
  );
}

export function Notice({ tone = "info", title, children }: { tone?: "info" | "warn" | "error" | "ok"; title?: string; children: ReactNode }) {
  return (
    <div className={`notice notice--${tone}`} role={tone === "error" ? "alert" : "note"}>
      {title && <p className="notice__title">{title}</p>}
      {children}
    </div>
  );
}

const STATUS_TEXT: Record<string, string> = {
  ok: "answered",
  error: "failed",
  skipped: "not asked",
  no_match: "no matching record",
  disabled: "turned off",
};

/** Which providers answered this request. Partial outages are shown, not hidden. */
export function ProviderStatusRow({ statuses }: { statuses: ProviderStatus[] }) {
  if (!statuses?.length) return null;
  const failed = statuses.filter((s) => s.status === "error");
  return (
    <div className="pstatus">
      <ul className="pstatus__list" aria-label="Source status for this request">
        {statuses.map((s) => (
          <li key={s.provider} className={`pstatus__item pstatus__item--${s.status}`}>
            <span className="pstatus__dot" aria-hidden="true" />
            {providerName(s.provider)}
            <span className="pstatus__state">
              {STATUS_TEXT[s.status] ?? s.status}
              {typeof s.count === "number" && s.status === "ok" ? ` (${s.count})` : ""}
            </span>
          </li>
        ))}
      </ul>
      {failed.length > 0 && (
        <p className="pstatus__note small">
          {failed.map((f) => {
            const msg = f.error?.message ?? "error";
            return msg.startsWith("skipped:")
              ? `${providerName(f.provider)} was skipped: ${msg.slice(9)}. `
              : `${providerName(f.provider)} could not be reached (${msg}). `;
          })}
          Results from the other sources are shown.
        </p>
      )}
    </div>
  );
}
