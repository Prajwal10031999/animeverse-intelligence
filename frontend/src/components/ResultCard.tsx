import { countryLabel, truncate } from "../lib/format.ts";
import { Link, personPath, titlePath } from "../lib/router.tsx";
import type { PersonResult, WorkResult } from "../lib/types.ts";
import { StatusBadge, TypeBadge } from "./Badges.tsx";
import { Cover } from "./Cover.tsx";
import { SourceMark } from "./Provenance.tsx";

export function WorkCard({ r }: { r: WorkResult }) {
  const counts = [
    r.episodes != null ? `${r.episodes} episode${r.episodes === 1 ? "" : "s"}` : null,
    r.chapters != null ? `${r.chapters} chapter${r.chapters === 1 ? "" : "s"}` : null,
  ].filter(Boolean);
  const alts = r.alternative_titles.filter((t) => t !== r.title && t !== r.original_title).slice(0, 3);
  return (
    <article className="rcard" aria-labelledby={`rc-${r.ref}`}>
      <Link to={titlePath(r.ref)} className="rcard__cover" tabIndex={-1} aria-hidden="true">
        <Cover src={r.cover_url} title={r.title} size="sm" label={r.content_label} />
      </Link>
      <div className="rcard__body">
        <div className="rcard__badges">
          <TypeBadge label={r.content_label} anime={r.is_anime} />
          <StatusBadge status={r.status} />
          {r.year && <span className="rcard__year">{r.year}</span>}
        </div>
        <h3 className="rcard__title" id={`rc-${r.ref}`}>
          <Link to={titlePath(r.ref)}>{r.title}</Link>
        </h3>
        {r.original_title && r.original_title !== r.title && (
          <p className="rcard__orig cjk" lang={r.country === "KR" ? "ko" : r.country === "CN" || r.country === "TW" ? "zh" : "ja"}>
            {r.original_title}
          </p>
        )}
        {alts.length > 0 && <p className="rcard__alts small muted">Also: {alts.join(" · ")}</p>}
        {r.description && <p className="rcard__desc small">{truncate(r.description, 220)}</p>}
        <p className="rcard__meta xsmall muted">
          {[r.format, countryLabel(r.country), ...counts].filter(Boolean).join(" · ") || "Format details unknown"}
        </p>
        <div className="rcard__sources" aria-label="Sources">
          {r.sources.map((s) => (
            <SourceMark key={s.ref} provider={s.provider} url={s.url} />
          ))}
        </div>
      </div>
    </article>
  );
}

export function PersonCard({ r }: { r: PersonResult }) {
  const known = (r.known_for as (string | { title: string; role?: string | null })[])
    .slice(0, 4)
    .map((k) => (typeof k === "string" ? k : k.role ? `${k.title} (${k.role})` : k.title));
  const kindLabel = r.kind === "studio" ? (r.is_animation_studio ? "Animation studio" : "Studio / company") : r.kind === "character" ? "Character" : "Person";
  return (
    <article className="rcard rcard--person" aria-labelledby={`rc-${r.ref}`}>
      <div className="rcard__cover">
        <Cover src={r.image} title={r.title} size="sm" label={kindLabel} />
      </div>
      <div className="rcard__body">
        <div className="rcard__badges">
          <TypeBadge label={kindLabel} />
        </div>
        <h3 className="rcard__title" id={`rc-${r.ref}`}>
          {r.kind === "character" ? r.title : <Link to={personPath(r.ref)}>{r.title}</Link>}
        </h3>
        {r.original_title && <p className="rcard__orig cjk">{r.original_title}</p>}
        {r.occupations.length > 0 && <p className="small">{r.occupations.join(", ")}</p>}
        {known.length > 0 ? (
          <p className="small muted">Known for: {known.join(" · ")}</p>
        ) : (
          <p className="small muted">No credited works returned by the source.</p>
        )}
        <div className="rcard__sources" aria-label="Sources">
          {r.sources.map((s) => (
            <SourceMark key={s.ref} provider={s.provider} url={s.url} />
          ))}
        </div>
      </div>
    </article>
  );
}
