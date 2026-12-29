import { useEffect } from "react";
import { TypeBadge } from "../components/Badges.tsx";
import { Cover } from "../components/Cover.tsx";
import { SourceMark } from "../components/Provenance.tsx";
import { EmptyState, ErrorState, Notice, ProviderStatusRow, Skeleton } from "../components/States.tsx";
import { api } from "../lib/api.ts";
import { formatTimestamp, plainText, safeHref, truncate } from "../lib/format.ts";
import { Link, titlePath } from "../lib/router.tsx";
import type { RelationEdge } from "../lib/types.ts";
import { useAsync } from "../lib/useAsync.ts";

function Works({ works, caption }: { works: RelationEdge[]; caption: string }) {
  const sorted = [...works].sort((a, b) => (b.target_year ?? 0) - (a.target_year ?? 0));
  return (
    <div className="table-wrap">
      <table className="table">
        <caption className="visually-hidden">{caption}</caption>
        <thead>
          <tr>
            <th scope="col">Year</th>
            <th scope="col">Title</th>
            <th scope="col">Medium</th>
            <th scope="col">Credit</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((w, i) => (
            <tr key={`${w.target_ref}-${w.relation}-${i}`}>
              <td>{w.target_year ?? "—"}</td>
              <th scope="row">{w.target_ref ? <Link to={titlePath(w.target_ref)}>{w.target_title}</Link> : w.target_title}</th>
              <td>{[w.target_media_type, w.target_format].filter(Boolean).join(" · ") || "—"}</td>
              <td>{w.relation}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const fmtBirth = (b: { year: number | null; month: number | null; day: number | null }) => {
  if (!b?.year && !b?.month) return null;
  const months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  return [b.day, b.month ? months[b.month - 1] : null, b.year].filter(Boolean).join(" ");
};

export function PersonPage({ refId }: { refId: string }) {
  const res = useAsync(() => api.person(refId), [refId]);
  useEffect(() => {
    if (res.data) document.title = `${res.data.name} · AnimeVerse`;
  }, [res.data]);

  if (res.loading)
    return (
      <div className="page">
        <h1 className="visually-hidden">Loading</h1>
        <Skeleton cover lines={4} />
      </div>
    );
  if (res.error)
    return (
      <div className="page">
        <h1 className="visually-hidden">Unavailable</h1>
        <ErrorState error={res.error} onRetry={res.reload} />
      </div>
    );
  const p = res.data!;
  const kindLabel = p.kind === "studio" ? (p.is_animation_studio ? "Animation studio" : "Company") : "Person";
  const birth = fmtBirth(p.birth_date);
  return (
    <div className="page person-page">
      <div className="person-head">
        <Cover src={p.image} title={p.name} size="md" label={kindLabel} />
        <div>
          <TypeBadge label={kindLabel} />
          <h1>{p.name}</h1>
          {p.native_name && <p className="title-hero__native cjk">{p.native_name}</p>}
          {p.alternative_names.length > 0 && <p className="small muted">Also credited as {p.alternative_names.slice(0, 5).join(" · ")}</p>}
          <dl className="facts facts--inline">
            {p.occupations.length > 0 && (
              <div className="fact">
                <dt className="fact__label">Occupation</dt>
                <dd className="fact__value">{p.occupations.join(", ")}</dd>
              </div>
            )}
            {birth && (
              <div className="fact">
                <dt className="fact__label">Born</dt>
                <dd className="fact__value">{birth}</dd>
              </div>
            )}
            {p.home_town && (
              <div className="fact">
                <dt className="fact__label">Home town</dt>
                <dd className="fact__value">{p.home_town}</dd>
              </div>
            )}
          </dl>
          <p className="xsmall">
            Record: <SourceMark provider={p.provider} url={p.url} /> · retrieved {formatTimestamp(p.retrieved_at)}
          </p>
        </div>
      </div>

      <ProviderStatusRow statuses={p.provider_status} />

      <section aria-labelledby="bio-h" className="person-section">
        <h2 id="bio-h" className="section-title">
          Biography
        </h2>
        {p.description ? (
          <>
            {plainText(p.description)
              .split("\n\n")
              .slice(0, 6)
              .map((para, i) => (
                <p key={i}>{para}</p>
              ))}
            <p className="xsmall muted">
              Text as published by <SourceMark provider={p.provider} url={p.url} />
            </p>
          </>
        ) : (
          <p className="muted">{p.description_note ?? "The source has no biography for this entry."}</p>
        )}
        {p.wikipedia && (
          <Notice tone="info" title="Wikipedia">
            <p className="small">{truncate(p.wikipedia.extract, 420)}</p>
            <p className="xsmall">
              <a href={safeHref(p.wikipedia.url) ?? undefined} target="_blank" rel="noopener noreferrer">
                {p.wikipedia.title}
              </a>{" "}
              · {p.wikipedia.confidence} confidence match ({p.wikipedia.match_reason}) · {p.wikipedia.license}
            </p>
          </Notice>
        )}
      </section>

      <section aria-labelledby="works-h" className="person-section">
        <h2 id="works-h" className="section-title">
          {p.kind === "studio" ? "Productions" : "Credited works"}
        </h2>
        {p.works.length ? (
          <Works works={p.works} caption="Credited works" />
        ) : (
          <EmptyState title="No credits returned">The source lists no works for this entry.</EmptyState>
        )}
      </section>

      {p.voice_roles.length > 0 && (
        <section aria-labelledby="va-h" className="person-section">
          <h2 id="va-h" className="section-title">
            Voice roles
          </h2>
          <Works works={p.voice_roles} caption="Voice roles" />
        </section>
      )}
      <p className="xsmall muted">
        People and studios are matched by the source&apos;s own ID. Two people with the same name are never merged.
      </p>
    </div>
  );
}
