import { useEffect } from "react";
import { Chip, StatusBadge, TypeBadge } from "../components/Badges.tsx";
import { Cover } from "../components/Cover.tsx";
import { LibraryControls } from "../components/LibraryControls.tsx";
import { ConflictMark, ProvenanceKey, SourceMark, UnknownMark } from "../components/Provenance.tsx";
import { ReportPanel } from "../components/ReportPanel.tsx";
import { Tabs } from "../components/Tabs.tsx";
import { EmptyState, ErrorState, Loading, Notice, ProviderStatusRow, Skeleton } from "../components/States.tsx";
import { api } from "../lib/api.ts";
import {
  countryLabel,
  fieldLabel,
  formatFuzzyDate,
  formatScore,
  formatTimestamp,
  plainText,
  providerName,
  relationLabel,
  roleRank,
  safeHref,
  statusLabel,
  truncate,
} from "../lib/format.ts";
import { DEPTHS, SPOILERS, usePref, type Depth, type SpoilerMode } from "../lib/prefs.ts";
import { Link, personPath, relationsPath, titlePath, useRouter } from "../lib/router.tsx";
import type { EntityBundle, Field, RelationEdge } from "../lib/types.ts";
import { useAsync } from "../lib/useAsync.ts";

const TAB_IDS = ["overview", "story", "timeline", "characters", "creators", "adaptations", "related", "counts", "reception", "sources"] as const;
type TabId = (typeof TAB_IDS)[number];

function fieldText(f: Field): string {
  if (f.field.endsWith("_date")) return formatFuzzyDate((f.value ?? f.display) as string) ?? String(f.display ?? f.value);
  if (f.field === "country") return countryLabel(String(f.value)) ?? String(f.display ?? f.value);
  if (f.field === "status") return f.display ?? statusLabel(String(f.value));
  if (f.field === "episode_minutes" && typeof f.value === "number") return `${f.value} min`;
  return f.display ?? String(f.value);
}

/** One metadata value with its provenance; conflicts expand to show every source's observation. */
export function FieldRow({ name, field }: { name: string; field: Field | undefined }) {
  const has = field && field.value !== null && field.value !== undefined && field.value !== "";
  return (
    <div className="fact">
      <dt className="fact__label">{fieldLabel(name)}</dt>
      <dd className="fact__value">
        {has ? (
          <>
            <span className="fact__text">{fieldText(field!)}</span>
            <SourceMark provider={field!.provider} url={field!.source_url} />
            {field!.conflict && <ConflictMark note={field!.note} />}
            {field!.conflict && (
              <details className="fact__obs">
                <summary className="xsmall">What each source says</summary>
                <ul className="xsmall">
                  {field!.observations.map((o, i) => (
                    <li key={i}>
                      <SourceMark provider={o.provider} url={o.source_url} />{" "}
                      {o.display ?? (o.original === null || o.original === undefined ? "no value" : String(o.original))}
                      <span className="muted"> · {o.status === "selected" ? "shown" : o.status.replace(/_/g, " ")}</span>
                    </li>
                  ))}
                </ul>
                {field!.note && <p className="xsmall muted">{field!.note}</p>}
              </details>
            )}
          </>
        ) : (
          <UnknownMark note={field?.note} />
        )}
      </dd>
    </div>
  );
}

function RelationTable({ edges, empty }: { edges: RelationEdge[]; empty: string }) {
  if (!edges.length) return <p className="muted">{empty}</p>;
  const sorted = [...edges].sort((a, b) => (a.target_year ?? 9999) - (b.target_year ?? 9999));
  return (
    <div className="table-wrap">
      <table className="table">
        <caption className="visually-hidden">Related works</caption>
        <thead>
          <tr>
            <th scope="col">Relationship</th>
            <th scope="col">Title</th>
            <th scope="col">Medium / format</th>
            <th scope="col">Year</th>
            <th scope="col">Status</th>
            <th scope="col">Source</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((e, i) => (
            <tr key={`${e.target_ref ?? e.target_title}-${i}`}>
              <td>{relationLabel(e.relation)}</td>
              <th scope="row">
                {e.target_ref ? <Link to={titlePath(e.target_ref)}>{e.target_title}</Link> : e.target_title}
              </th>
              <td>{[e.target_media_type, e.target_format].filter(Boolean).join(" · ") || "—"}</td>
              <td>{e.target_year ?? "—"}</td>
              <td>{e.target_status ? statusLabel(e.target_status) : "—"}</td>
              <td>
                <SourceMark provider={e.provider} url={e.url} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Overview({ b }: { b: EntityBundle }) {
  const [spoiler] = usePref<SpoilerMode>("spoilers", SPOILERS, "safe");
  const syn = b.synopses[0];
  const visibleTags = b.tags.filter((t) => spoiler === "full" || !t.is_spoiler);
  const hiddenTags = b.tags.length - visibleTags.length;
  const keys = ["content_type", "format", "country", "status", "start_date", "end_date", "source_material", "demographic"];
  return (
    <div className="overview">
      <section aria-labelledby="ov-syn">
        <h2 id="ov-syn" className="section-title">
          Synopsis
        </h2>
        {syn ? (
          <>
            <p className="synopsis">{truncate(syn.text, 700)}</p>
            <p className="xsmall muted">
              Publisher-style synopsis as published by <SourceMark provider={syn.provider} url={syn.url} />. Open
              the Story tab for the summary in your chosen spoiler mode.
            </p>
          </>
        ) : (
          <p className="muted">No connected source provides a synopsis for this title.</p>
        )}
      </section>
      <section aria-labelledby="ov-facts">
        <h2 id="ov-facts" className="section-title">
          Key facts
        </h2>
        <dl className="facts">
          {keys.map((k) => (
            <FieldRow key={k} name={k} field={b.fields[k]} />
          ))}
        </dl>
      </section>
      {(b.genres.length > 0 || visibleTags.length > 0) && (
        <section aria-labelledby="ov-genres">
          <h2 id="ov-genres" className="section-title">
            Genres &amp; tags
          </h2>
          <div className="chips">
            {b.genres.map((g) => (
              <Chip key={g}>{g}</Chip>
            ))}
            {visibleTags.slice(0, 18).map((t) => (
              <span key={t.name} className={`chip chip--tag${t.is_spoiler ? " chip--spoiler" : ""}`}>
                {t.name}
                {t.is_spoiler && <span className="visually-hidden"> (spoiler tag)</span>}
              </span>
            ))}
          </div>
          {hiddenTags > 0 && (
            <p className="xsmall muted">
              {hiddenTags} spoiler tag{hiddenTags === 1 ? "" : "s"} hidden in spoiler-free mode.
            </p>
          )}
        </section>
      )}
      {b.adaptations.length > 0 && (
        <section aria-labelledby="ov-ad">
          <h2 id="ov-ad" className="section-title">
            {b.media_type === "anime" ? "Source material" : "Adapted as"}
          </h2>
          <ul className="mini-rel">
            {b.adaptations.slice(0, 6).map((e, i) => (
              <li key={i}>
                <span className="mini-rel__rel">{relationLabel(e.relation)}</span>{" "}
                {e.target_ref ? <Link to={titlePath(e.target_ref)}>{e.target_title}</Link> : e.target_title}{" "}
                <span className="muted small">
                  {[e.target_format, e.target_year].filter(Boolean).join(", ")}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function Story({ b }: { b: EntityBundle }) {
  const [spoiler] = usePref<SpoilerMode>("spoilers", SPOILERS, "safe");
  return (
    <div className="story">
      <ReportPanel entityRef={b.ref} title={b.titles.preferred} />
      {b.synopses.length > 0 && (
        <details className="block-details">
          <summary>
            Provider synopses, verbatim ({b.synopses.length})
            {spoiler === "safe" && <span className="xsmall muted"> — shown as published; may mention later events</span>}
          </summary>
          {b.synopses.map((s) => (
            <figure key={s.provider} className="quote">
              <blockquote>
                {plainText(s.text)
                  .split("\n\n")
                  .map((p, i) => (
                    <p key={i}>{p}</p>
                  ))}
              </blockquote>
              <figcaption className="xsmall">
                <SourceMark provider={s.provider} url={s.url} /> · retrieved {formatTimestamp(s.retrieved_at)}
              </figcaption>
            </figure>
          ))}
        </details>
      )}
    </div>
  );
}

function Timeline({ b }: { b: EntityBundle }) {
  if (!b.timeline.length) return <EmptyState title="No dated releases">No source reports release dates for this title or its relations.</EmptyState>;
  return (
    <ol className="timeline">
      {b.timeline.map((t, i) => (
        <li key={i} className={`timeline__item${t.is_self ? " is-self" : ""}`}>
          <span className="timeline__date">{formatFuzzyDate(t.date) ?? "Date unknown"}</span>
          <span className="timeline__body">
            <span className="timeline__label">{t.label}</span>
            {t.is_self ? (
              <strong>{t.title} (this page)</strong>
            ) : t.ref ? (
              <Link to={titlePath(t.ref)}>{t.title}</Link>
            ) : (
              t.title
            )}
            <SourceMark provider={t.provider} url={t.url} />
          </span>
        </li>
      ))}
    </ol>
  );
}

function Characters({ b }: { b: EntityBundle }) {
  if (!b.characters.length) return <EmptyState title="No character data">None of the connected sources list characters for this title.</EmptyState>;
  return (
    <ul className="people-grid">
      {b.characters.map((c, i) => (
        <li key={`${c.ref}-${i}`} className="person-tile">
          <Cover src={c.image} title={c.name} size="sm" />
          <div>
            <p className="person-tile__name">
              {safeHref(c.url) ? (
                <a href={safeHref(c.url)!} target="_blank" rel="noopener noreferrer">
                  {c.name}
                </a>
              ) : (
                c.name
              )}
            </p>
            {c.native_name && <p className="xsmall cjk muted">{c.native_name}</p>}
            {c.role && <p className="xsmall">{c.role.charAt(0) + c.role.slice(1).toLowerCase()} character</p>}
            {c.voice_actors.length > 0 && (
              <p className="xsmall muted">
                Voice:{" "}
                {c.voice_actors.map((v, j) => (
                  <span key={j}>
                    {j > 0 && ", "}
                    {v.ref ? <Link to={personPath(v.ref)}>{v.name}</Link> : v.name}
                    {v.role ? ` (${v.role})` : ""}
                  </span>
                ))}
              </p>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}

const ORG_ROLE: Record<string, string> = {
  animation_studio: "Animation studio",
  studio: "Studio",
  producer: "Producer",
  licensor: "Licensor",
  publisher: "Publisher",
  serialization: "Serialised in",
  magazine: "Serialised in",
};

function Creators({ b }: { b: EntityBundle }) {
  const staff = [...b.staff].sort((x, y) => roleRank(x.role) - roleRank(y.role));
  return (
    <div className="creators">
      <section aria-labelledby="cr-staff">
        <h2 id="cr-staff" className="section-title">
          {b.media_type === "anime" ? "Original creators & production staff" : "Authors & artists"}
        </h2>
        {staff.length ? (
          <ul className="credit-list">
            {staff.map((p, i) => (
              <li key={`${p.ref}-${p.role}-${i}`}>
                <span className="credit-list__role">{p.role}</span>
                <span className="credit-list__name">
                  {p.ref ? <Link to={personPath(p.ref)}>{p.name}</Link> : p.name}
                  {p.native_name && <span className="cjk muted small"> {p.native_name}</span>}
                </span>
                <SourceMark provider={p.provider} url={p.url} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">No staff credits are available from the connected sources.</p>
        )}
        {b.media_type === "anime" && (
          <p className="xsmall muted">
            Credits are specific to this adaptation. The original author is not assumed to be involved in the anime
            beyond the “Original creator” credit.
          </p>
        )}
      </section>
      <section aria-labelledby="cr-org">
        <h2 id="cr-org" className="section-title">
          Studios, publishers &amp; companies
        </h2>
        {b.organizations.length ? (
          <ul className="credit-list">
            {b.organizations.map((o, i) => (
              <li key={`${o.ref}-${o.role}-${i}`}>
                <span className="credit-list__role">
                  {ORG_ROLE[o.role] ?? o.role.replace(/_/g, " ")}
                  {o.is_main && o.role.includes("studio") ? " (main)" : ""}
                </span>
                <span className="credit-list__name">{o.ref ? <Link to={personPath(o.ref)}>{o.name}</Link> : o.name}</span>
                <SourceMark provider={o.provider} url={o.url} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">No companies are listed by the connected sources.</p>
        )}
      </section>
    </div>
  );
}

function Counts({ b }: { b: EntityBundle }) {
  const keys = b.media_type === "anime" ? ["episodes", "episode_minutes", "season", "start_date", "end_date"] : ["chapters", "volumes", "start_date", "end_date"];
  return (
    <div>
      <dl className="facts">
        {keys.map((k) => (
          <FieldRow key={k} name={k} field={b.fields[k]} />
        ))}
      </dl>
      {b.next_episode?.episode && (
        <Notice tone="info">
          <p>
            Episode {b.next_episode.episode} is scheduled
            {b.next_episode.airing_at
              ? ` for ${formatTimestamp(typeof b.next_episode.airing_at === "number" ? new Date(b.next_episode.airing_at * 1000).toISOString() : b.next_episode.airing_at)}`
              : ""}{" "}
            (AniList airing schedule).
          </p>
        </Notice>
      )}
      <p className="xsmall muted">
        Counts are only shown when a source reports them. Ongoing series often have no final count, so “Unknown” is
        expected while a work is releasing.
      </p>
    </div>
  );
}

function Reception({ b }: { b: EntityBundle }) {
  if (!b.scores.length)
    return <EmptyState title="No ratings available">None of the connected sources publish a score for this title.</EmptyState>;
  return (
    <div>
      <ul className="scores">
        {b.scores.map((s) => (
          <li key={s.label} className="score">
            <span className="score__value">{formatScore(s.value, s.scale)}</span>
            <span className="score__label">{s.label}</span>
            <span className="xsmall muted">{s.votes ? `${s.votes.toLocaleString()} votes · ` : ""}</span>
            <SourceMark provider={s.provider} url={b.sources.find((x) => x.provider === s.provider)?.url} />
          </li>
        ))}
      </ul>
      <p className="xsmall muted">
        These are community averages from each site&apos;s users, not critic reviews. They use different scales and
        audiences, so they are shown side by side rather than combined.
      </p>
    </div>
  );
}

function Sources({ b }: { b: EntityBundle }) {
  const conflicted = Object.values(b.fields).filter((f) => f.conflict);
  return (
    <div className="sources-tab">
      <section aria-labelledby="src-records">
        <h2 id="src-records" className="section-title">
          Linked records
        </h2>
        <ul className="srclist">
          {b.sources.map((s) => (
            <li key={s.ref}>
              <SourceMark provider={s.provider} url={s.url} />
              <span className="small">
                {s.link_method === "primary" ? "Primary record" : `Linked by ${s.link_method?.replace(/_/g, " ") ?? "provider ID"}`}
                {s.detail_level ? ` · ${s.detail_level} detail` : ""} · retrieved {formatTimestamp(s.retrieved_at) ?? "—"}
              </span>
            </li>
          ))}
        </ul>
        <ProviderStatusRow statuses={b.provider_status} />
      </section>

      <section aria-labelledby="src-wiki">
        <h2 id="src-wiki" className="section-title">
          Wikipedia <span className="section-title__src">via our Wikipedia MCP server</span>
        </h2>
        {b.wikipedia ? (
          <div className="wiki">
            <p>
              <a href={safeHref(b.wikipedia.url) ?? undefined} target="_blank" rel="noopener noreferrer">
                {b.wikipedia.title}
              </a>{" "}
              <span className={`conf conf--${b.wikipedia.confidence}`}>{b.wikipedia.confidence} confidence match</span>
            </p>
            <p className="small muted">Matched by: {b.wikipedia.match_reason}</p>
            <p className="small">{truncate(b.wikipedia.extract, 500)}</p>
            <p className="xsmall muted">
              {b.wikipedia.license} · retrieved {formatTimestamp(b.wikipedia.retrieved_at)}
            </p>
          </div>
        ) : (
          <p className="muted small">No Wikipedia article was matched with enough confidence, or Wikipedia was unavailable.</p>
        )}
      </section>

      <section aria-labelledby="src-conf">
        <h2 id="src-conf" className="section-title">
          Coverage &amp; agreement
        </h2>
        <p>
          Evidence coverage: <strong className={`conf conf--${b.confidence.level}`}>{b.confidence.level}</strong>
        </p>
        <ul className="small">
          {b.confidence.reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
        <p className="xsmall muted">
          Coverage describes how many independent sources were linked and whether they agree. It is not a probability
          that the information is true.
        </p>
        {b.missing_fields.length > 0 && (
          <p className="small">
            <strong>No source reports:</strong> {b.missing_fields.map(fieldLabel).join(", ")}
          </p>
        )}
      </section>

      {conflicted.length > 0 && (
        <section aria-labelledby="src-conflicts">
          <h2 id="src-conflicts" className="section-title">
            Where sources disagree
          </h2>
          <dl className="facts">
            {conflicted.map((f) => (
              <FieldRow key={f.field} name={f.field} field={f} />
            ))}
          </dl>
        </section>
      )}

      <details className="block-details">
        <summary>All field-level evidence</summary>
        <div className="table-wrap">
          <table className="table table--compact">
            <thead>
              <tr>
                <th scope="col">Field</th>
                <th scope="col">Shown value</th>
                <th scope="col">Observations</th>
              </tr>
            </thead>
            <tbody>
              {Object.values(b.fields).map((f) => (
                <tr key={f.field}>
                  <th scope="row">{fieldLabel(f.field)}</th>
                  <td>{f.value === null || f.value === undefined ? "Unknown" : fieldText(f)}</td>
                  <td>
                    {f.observations.map((o, i) => (
                      <div key={i} className="xsmall">
                        {providerName(o.provider)}: {o.display ?? (o.original == null ? "—" : String(o.original))} ({o.status.replace(/_/g, " ")}, {formatTimestamp(o.retrieved_at)})
                      </div>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>

      {b.external_links.length > 0 && (
        <section aria-labelledby="src-ext">
          <h2 id="src-ext" className="section-title">
            Official &amp; external links <span className="section-title__src">as listed by the providers</span>
          </h2>
          <ul className="small">
            {b.external_links
              .filter((l) => safeHref(l.url))
              .map((l, i) => (
                <li key={i}>
                  <a href={safeHref(l.url)!} target="_blank" rel="noopener noreferrer">
                    {l.site ?? l.url}
                  </a>
                  {l.type ? <span className="muted"> · {l.type.toLowerCase()}</span> : null}
                </li>
              ))}
          </ul>
        </section>
      )}
      <ProvenanceKey />
    </div>
  );
}

export function TitlePage({ refId }: { refId: string }) {
  const { location, navigate } = useRouter();
  const res = useAsync(() => api.entity(refId), [refId]);
  const tabParam = location.search.get("tab");
  const tab: TabId = (TAB_IDS as readonly string[]).includes(tabParam ?? "") ? (tabParam as TabId) : "overview";
  const [depth] = usePref<Depth>("depth", DEPTHS, "quick");
  const [spoiler] = usePref<SpoilerMode>("spoilers", SPOILERS, "safe");

  useEffect(() => {
    if (res.data) document.title = `${res.data.titles.preferred} (${res.data.content_label}) · AnimeVerse`;
  }, [res.data]);

  const setTab = (id: string) => {
    const sp = new URLSearchParams(location.search);
    if (id === "overview") sp.delete("tab");
    else sp.set("tab", id);
    const qs = sp.toString();
    navigate(`${location.path}${qs ? `?${qs}` : ""}`, { replace: true, scroll: false });
  };

  if (res.loading)
    return (
      <div className="page title-page">
        <h1 className="visually-hidden">Loading title</h1>
        <Loading
          label="Fetching this title from every enabled source and cross-checking the details…"
          slowHint="A slow source gets about 10 seconds; the page then opens with what the others returned."
        />
        <Skeleton cover lines={5} />
      </div>
    );
  if (res.error)
    return (
      <div className="page title-page">
        <h1 className="visually-hidden">Title unavailable</h1>
        <ErrorState error={res.error} onRetry={res.reload} />
      </div>
    );
  const b = res.data!;
  const t = b.titles;
  const altTitles = t.alternatives.filter((x) => x !== t.preferred && x !== t.native && x !== t.romaji);

  const tabs = [
    { id: "overview", label: "Overview" },
    { id: "story", label: "Story" },
    { id: "timeline", label: "Timeline", count: b.timeline.length },
    { id: "characters", label: "Characters", count: b.characters.length },
    { id: "creators", label: "Creators", count: b.staff.length + b.organizations.length },
    { id: "adaptations", label: "Adaptations", count: b.adaptations.length },
    { id: "related", label: "Related", count: b.related.length },
    { id: "counts", label: b.media_type === "anime" ? "Episodes" : "Chapters & volumes" },
    { id: "reception", label: "Ratings", count: b.scores.length },
    { id: "sources", label: "Sources", count: b.sources.length },
  ];

  return (
    <div className="title-page">
      <section className="title-hero">
        {(b.banner_url || b.cover_url) && (
          <div
            className={`title-hero__backdrop${b.banner_url ? " is-banner" : ""}`}
            style={{ backgroundImage: `url("${b.banner_url || b.cover_url}")` }}
            aria-hidden="true"
          />
        )}
        <div className="page title-hero__inner">
          <Cover src={b.cover_url} title={t.preferred} size="lg" label={b.content_label} />
          <div className="title-hero__text">
            <div className="rcard__badges">
              <TypeBadge label={b.content_label} anime={b.media_type === "anime"} />
              <StatusBadge status={(b.fields.status?.value as string) ?? "unknown"} />
              {b.is_adult && <span className="badge badge--adult">18+</span>}
            </div>
            <h1 className="title-hero__title">{t.preferred}</h1>
            {t.native && (
              <p className="title-hero__native cjk" lang={b.fields.country?.value === "KR" ? "ko" : b.fields.country?.value === "CN" ? "zh" : "ja"}>
                {t.native}
              </p>
            )}
            {t.romaji && t.romaji !== t.preferred && <p className="title-hero__romaji">{t.romaji}</p>}
            {altTitles.length > 0 && (
              <p className="small muted">
                <span className="visually-hidden">Alternative titles: </span>Also known as {altTitles.slice(0, 5).join(" · ")}
              </p>
            )}
            <p className="small title-hero__meta">
              {[
                b.fields.format?.display ?? (b.fields.format?.value as string | undefined),
                countryLabel(b.fields.country?.value as string),
                formatFuzzyDate(b.fields.start_date?.value as string),
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
            <div className="title-hero__links">
              <Link to={relationsPath(b.ref)} className="btn btn--ghost small">
                Explore adaptations &amp; relations
              </Link>
              <span className="xsmall muted">
                Last checked {formatTimestamp(b.last_checked)} ·{" "}
                <span className="sr-inline">
                  {depth === "deep" ? "Deep dive" : "Quick overview"}, {spoiler === "full" ? "full spoilers" : "spoiler-free"}
                </span>
              </span>
            </div>
            <LibraryControls bundle={b} />
          </div>
        </div>
      </section>

      <div className="page">
        {b.provider_status.some((s) => s.status === "error") && (
          <div className="outage-line">
            <ProviderStatusRow statuses={b.provider_status} />
          </div>
        )}
        <Tabs tabs={tabs} active={tab} onChange={setTab} label="Title sections">
          {tab === "overview" && <Overview b={b} />}
          {tab === "story" && <Story b={b} />}
          {tab === "timeline" && <Timeline b={b} />}
          {tab === "characters" && <Characters b={b} />}
          {tab === "creators" && <Creators b={b} />}
          {tab === "adaptations" && (
            <>
              <RelationTable
                edges={b.adaptations}
                empty={b.media_type === "anime" ? "No source material or other adaptations are listed by the sources." : "No adaptations are listed by the sources."}
              />
              <p className="small">
                <Link to={relationsPath(b.ref)}>Open the relationship explorer</Link> to follow sequels, remakes and
                alternate adaptations two steps out.
              </p>
            </>
          )}
          {tab === "related" && <RelationTable edges={b.related} empty="No sequels, prequels, spin-offs or side stories are listed." />}
          {tab === "counts" && <Counts b={b} />}
          {tab === "reception" && <Reception b={b} />}
          {tab === "sources" && <Sources b={b} />}
        </Tabs>
      </div>
    </div>
  );
}
