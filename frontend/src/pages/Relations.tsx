import { useEffect, useState } from "react";
import { Segmented } from "../components/Segmented.tsx";
import { EmptyState, ErrorState, Skeleton } from "../components/States.tsx";
import { SourceMark } from "../components/Provenance.tsx";
import { api } from "../lib/api.ts";
import { relationLabel } from "../lib/format.ts";
import { Link, titlePath } from "../lib/router.tsx";
import type { RelationGraph } from "../lib/types.ts";
import { useAsync } from "../lib/useAsync.ts";

type Node = RelationGraph["nodes"][number];

const yearOf = (n: Node) => {
  const y = Number(String(n.year ?? "").slice(0, 4));
  return Number.isFinite(y) && y > 0 ? y : null;
};

/** Franchise map: every work as a card in a chronological lane (original works vs. anime), with the
 *  provider-declared relationships listed under each card. Nothing is inferred from titles. */
export function RelationsPage({ refId }: { refId: string }) {
  const [depth, setDepth] = useState<"1" | "2">("1");
  const res = useAsync(() => api.relations(refId, depth === "2" ? 2 : 1), [refId, depth]);

  useEffect(() => {
    document.title = "Relationship explorer · AnimeVerse";
  }, []);

  const g = res.data;
  const root = g?.nodes.find((n) => n.root);
  const byRef = new Map(g?.nodes.map((n) => [n.ref, n]) ?? []);
  const lanes: { id: string; label: string; nodes: Node[] }[] = [
    { id: "print", label: "Manga, manhwa, novels & other print/web works", nodes: [] },
    { id: "anime", label: "Anime: series, films, OVAs, ONAs & specials", nodes: [] },
  ];
  for (const n of g?.nodes ?? []) (n.media_type === "anime" ? lanes[1] : lanes[0]).nodes.push(n);
  for (const l of lanes) l.nodes.sort((a, b) => (yearOf(a) ?? 9999) - (yearOf(b) ?? 9999));

  return (
    <div className="page relations-page">
      <p className="crumbs small">
        <Link to={titlePath(refId)}>← Back to {root?.title ?? "title"}</Link>
      </p>
      <h1>Adaptations &amp; relationships{root ? `: ${root.title}` : ""}</h1>
      <p className="muted">
        Each card is a separate work with its own record. Lines below a card are relationships declared by the
        source database — AnimeVerse does not link works just because their titles match.
      </p>
      <Segmented
        label="Reach"
        value={depth}
        onChange={setDepth}
        options={[
          { value: "1", label: "Direct relations" },
          { value: "2", label: "Two steps out", hint: "Also loads relations of related works (more requests)" },
        ]}
      />
      {res.loading ? (
        <Skeleton lines={6} />
      ) : res.error ? (
        <ErrorState error={res.error} onRetry={res.reload} />
      ) : g && g.nodes.length <= 1 ? (
        <EmptyState title="No declared relationships">The sources list no adaptations, sequels or related works for this title.</EmptyState>
      ) : g ? (
        <div className="lanes">
          {lanes
            .filter((l) => l.nodes.length)
            .map((l) => (
              <section key={l.id} className={`lane lane--${l.id}`} aria-labelledby={`lane-${l.id}`}>
                <h2 id={`lane-${l.id}`} className="lane__title">
                  {l.label}
                </h2>
                <ol className="lane__list">
                  {l.nodes.map((n) => {
                    const out = g.edges.filter((e) => e.from === n.ref);
                    return (
                      <li key={n.ref} className={`node${n.root ? " is-root" : ""}`}>
                        <p className="node__year">{yearOf(n) ?? "Year unknown"}</p>
                        <p className="node__title">
                          {n.root ? <strong>{n.title}</strong> : <Link to={titlePath(n.ref)}>{n.title}</Link>}
                        </p>
                        <p className="xsmall muted">{n.format ?? n.media_type}</p>
                        {out.length > 0 && (
                          <ul className="node__edges xsmall">
                            {out.map((e, i) => {
                              const t = byRef.get(e.to);
                              return (
                                <li key={i}>
                                  <span className="node__rel">{relationLabel(e.relation)}:</span> {t?.title ?? e.to}
                                  {t && yearOf(t) ? ` (${yearOf(t)})` : ""}
                                </li>
                              );
                            })}
                          </ul>
                        )}
                      </li>
                    );
                  })}
                </ol>
              </section>
            ))}
          <p className="xsmall muted">
            {g.note} Relationship data: <SourceMark provider="anilist" />
          </p>
        </div>
      ) : null}
    </div>
  );
}
