import { useEffect, useState } from "react";
import { api, type ApiError } from "../lib/api.ts";
import { formatTimestamp, plainText, providerName, safeHref } from "../lib/format.ts";
import { DEPTHS, SPOILERS, usePref, type Depth, type SpoilerMode } from "../lib/prefs.ts";
import type { Report } from "../lib/types.ts";
import { AiMark, DemoMark, SourceMark } from "./Provenance.tsx";
import { Segmented } from "./Segmented.tsx";
import { ErrorState, Loading, Notice } from "./States.tsx";

export function SummaryControls() {
  const [depth, setDepth] = usePref<Depth>("depth", DEPTHS, "quick");
  const [spoiler, setSpoiler] = usePref<SpoilerMode>("spoilers", SPOILERS, "safe");
  return (
    <div className="summary-controls">
      <Segmented
        label="Summary"
        name="depth"
        value={depth}
        onChange={setDepth}
        options={[
          { value: "quick", label: "Quick overview", hint: "Premise, setting, protagonist and themes" },
          { value: "deep", label: "Deep dive", hint: "Worldbuilding, arcs, factions and character development" },
        ]}
      />
      <Segmented
        label="Spoilers"
        name="spoilers"
        value={spoiler}
        onChange={setSpoiler}
        options={[
          { value: "safe", label: "Spoiler-free", hint: "No twists, deaths, identities or endings" },
          { value: "full", label: "Full spoilers", hint: "Plot through the documented endpoint" },
        ]}
      />
    </div>
  );
}

/** Turns "[E2]"-style markers into links to the evidence list; cited ids also come from `citations`. */
function Cites({ ids }: { ids: string[] }) {
  if (!ids.length) return null;
  return (
    <span className="cites">
      {ids.map((id) => (
        <a key={id} href={`#ev-${id}`} className="cite" aria-label={`Evidence ${id}`}>
          {id}
        </a>
      ))}
    </span>
  );
}

export function ReportView({ report }: { report: Report }) {
  const full = report.spoiler_mode === "full";
  return (
    <article className={`report${full ? " report--spoilers" : ""}`} aria-label={`${report.depth === "deep" ? "Deep-dive" : "Quick"} report`}>
      <header className="report__head">
        <div className="report__marks">
          <span className={`spoiler-flag spoiler-flag--${report.spoiler_mode}`}>
            <span aria-hidden="true">{full ? "⚠" : "✓"}</span> {report.spoiler_label}
          </span>
          {report.demo ? <DemoMark /> : report.ai_generated ? <AiMark label={`AI analysis · ${providerName(report.provider)}${report.model ? ` (${report.model})` : ""}`} /> : <SourceMark provider={null} label="Source excerpts only" />}
        </div>
        <p className="report__scope small">{report.scope_statement}</p>
      </header>

      {report.warnings.map((w) => (
        <Notice key={w} tone="warn">
          <p>{w}</p>
        </Notice>
      ))}
      {report.status === "rejected" && (
        <Notice tone="error" title="The generated report failed validation and was not shown">
          <p>
            The AI output did not pass the schema, citation or spoiler checks. Source excerpts are listed below instead.
          </p>
        </Notice>
      )}

      {report.summary && (
        <div className="report__summary">
          {plainText(report.summary)
            .split("\n\n")
            .map((p, i) => (
              <p key={i}>{p}</p>
            ))}
        </div>
      )}

      {report.sections.map((s) => (
        <section key={s.heading} className="report__section">
          <h3>{s.heading}</h3>
          {s.paragraphs.map((p, i) => (
            <p key={i} className={`para para--${p.kind}`}>
              {p.kind === "interpretation" && <span className="para__kind">Interpretation · </span>}
              {plainText(p.text)}
              <Cites ids={p.citations} />
            </p>
          ))}
        </section>
      ))}

      {report.themes.length > 0 && (
        <p className="small">
          <strong>Themes:</strong> {report.themes.join(", ")}
        </p>
      )}

      {report.insufficient_evidence.length > 0 && (
        <div className="report__gaps">
          <h4>Not covered by the evidence</h4>
          <ul>
            {report.insufficient_evidence.map((g) => (
              <li key={g}>{g}</li>
            ))}
          </ul>
        </div>
      )}

      <section className="evidence" aria-labelledby={`ev-h-${report.id}`}>
        <h3 id={`ev-h-${report.id}`}>Evidence used</h3>
        <ol className="evidence__list">
          {report.evidence.map((e) => {
            const href = safeHref(e.url);
            return (
              <li key={e.id} id={`ev-${e.id}`} className={`evidence__item${e.cited ? "" : " is-uncited"}`}>
                <span className="evidence__id">{e.id}</span>
                <div>
                  <p className="evidence__title">
                    {href ? (
                      <a href={href} target="_blank" rel="noopener noreferrer">
                        {e.title}
                        {e.section ? ` — ${e.section}` : ""}
                      </a>
                    ) : (
                      e.title
                    )}
                  </p>
                  <p className="xsmall muted">
                    {e.provider_name} · {e.kind} · retrieved {formatTimestamp(e.retrieved_at) ?? "unknown"}
                    {e.spoiler_risk !== "low" ? ` · spoiler risk: ${e.spoiler_risk}` : ""}
                    {e.cited ? "" : " · not cited in the text"}
                  </p>
                  <details>
                    <summary className="xsmall">Excerpt</summary>
                    <blockquote className="evidence__excerpt small">{plainText(e.excerpt)}</blockquote>
                  </details>
                </div>
              </li>
            );
          })}
        </ol>
      </section>

      <details className="trace">
        <summary className="small">How this report was produced</summary>
        <ol className="trace__list xsmall">
          {report.tool_trace.map((t, i) => (
            <li key={i}>
              <strong>{t.step}</strong>
              {t.tool ? ` · ${t.tool}` : ""}
              {t.ok === false ? " · failed" : ""}
              {t.detail ? ` — ${t.detail}` : ""}
            </li>
          ))}
        </ol>
        <p className="xsmall muted">
          Evidence retrieved {formatTimestamp(report.retrieved_at) ?? "—"} · report generated {formatTimestamp(report.generated_at)}
          {report.confidence?.level ? ` · evidence coverage: ${report.confidence.level}` : ""}
        </p>
      </details>
    </article>
  );
}

/** Loads (or generates) the report for the current depth/spoiler mode. Full-spoiler reports sit behind an
 *  explicit reveal so spoilers never appear just by opening a page. */
export function ReportPanel({ entityRef, title }: { entityRef: string; title: string }) {
  const [depth] = usePref<Depth>("depth", DEPTHS, "quick");
  const [spoiler] = usePref<SpoilerMode>("spoilers", SPOILERS, "safe");
  const [revealed, setRevealed] = useState(false);
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(false);
  const [tick, setTick] = useState(0);
  const [refresh, setRefresh] = useState(false);

  const gated = spoiler === "full" && !revealed;

  useEffect(() => {
    setRevealed(false);
  }, [entityRef]);

  useEffect(() => {
    if (gated) {
      setReport(null);
      return;
    }
    let alive = true;
    setLoading(true);
    setError(null);
    setReport(null);
    api
      .createReport(entityRef, depth, spoiler, refresh)
      .then((r) => alive && setReport(r))
      .catch((e: ApiError) => alive && setError(e))
      .finally(() => {
        if (alive) {
          setLoading(false);
          setRefresh(false);
        }
      });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [entityRef, depth, spoiler, gated, tick]);

  return (
    <div className="report-panel">
      <SummaryControls />
      {gated ? (
        <div className="spoiler-gate">
          <p>
            <strong>Full-spoiler report for {title}.</strong> It covers twists, deaths, hidden identities and the ending
            as far as the sources document them.
          </p>
          <button type="button" className="btn btn--warn" onClick={() => setRevealed(true)}>
            Show the full-spoiler report
          </button>
        </div>
      ) : loading ? (
        <Loading label={depth === "deep" ? "Gathering evidence and writing the deep dive…" : "Gathering evidence…"} />
      ) : error ? (
        <ErrorState error={error} onRetry={() => setTick((t) => t + 1)} title="The report could not be produced" />
      ) : report ? (
        <>
          <ReportView report={report} />
          <button
            type="button"
            className="btn btn--quiet small"
            onClick={() => {
              setRefresh(true);
              setTick((t) => t + 1);
            }}
          >
            Regenerate from fresh source data
          </button>
        </>
      ) : null}
    </div>
  );
}
