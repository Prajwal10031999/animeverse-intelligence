// Component rendering tests: server-side render to HTML and assert on the markup (no DOM library needed).
import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToString as rts } from "react-dom/server";
import { ConflictMark, SourceMark, UnknownMark } from "../../src/components/Provenance.tsx";
import { ReportView } from "../../src/components/ReportPanel.tsx";
import { ProviderStatusRow } from "../../src/components/States.tsx";
import { RouterProvider } from "../../src/lib/router.tsx";
import type { Field, Report } from "../../src/lib/types.ts";
import { FieldRow } from "../../src/pages/Title.tsx";

// React separates adjacent text nodes with <!-- --> in server output; strip them for readable assertions.
const renderToString = (node: React.ReactNode) => rts(node).replace(/<!-- -->/g, "");
const loc = { path: "/", search: new URLSearchParams() };
const wrap = (node: React.ReactNode) => renderToString(<RouterProvider initial={loc}>{node}</RouterProvider>);

function report(over: Partial<Report> = {}): Report {
  return {
    id: "r_1",
    entity_ref: "anilist:manga:30002",
    entity_id: "e_1",
    title: "Berserk",
    depth: "quick",
    spoiler_mode: "safe",
    spoiler_label: "Spoiler-free: premise and setting only",
    status: "complete",
    ai_generated: true,
    provider: "anthropic",
    model: "claude-haiku-5-5",
    demo: false,
    scope_statement: "Covers the original manga.",
    summary: "A mercenary's story.",
    sections: [
      {
        heading: "Premise",
        paragraphs: [
          { text: "Guts is a mercenary.", citations: ["E1"], kind: "fact" },
          { text: "It explores struggle against fate.", citations: ["E1", "E2"], kind: "interpretation" },
        ],
      },
    ],
    themes: ["Fate"],
    insufficient_evidence: ["Late arcs"],
    metadata: {},
    evidence: [
      { id: "E1", provider: "anilist", provider_name: "AniList", kind: "synopsis", title: "AniList synopsis", url: "https://anilist.co/manga/30002", retrieved_at: "2026-10-14T10:00:00Z", spoiler_risk: "low", section: null, excerpt: "x", cited: true },
      { id: "E2", provider: "wikipedia", provider_name: "Wikipedia", kind: "article", title: "Berserk (manga)", url: "javascript:alert(1)", retrieved_at: "2026-10-14T10:00:00Z", spoiler_risk: "high", section: "Plot", excerpt: "y", cited: true },
    ],
    warnings: [],
    tool_trace: [{ step: "validate", ok: true, detail: "passed" }],
    confidence: { level: "strong" },
    retrieved_at: "2026-10-14T10:00:00Z",
    generated_at: "2026-10-14T10:01:00Z",
    ...over,
  };
}

test("AI report: labelled as AI analysis, citations link to evidence, unsafe URLs not linked", () => {
  const html = renderToString(<ReportView report={report()} />);
  assert.match(html, /AI analysis · Anthropic \(claude-haiku-5-5\)/);
  assert.match(html, /href="#ev-E1"/);
  assert.match(html, /id="ev-E2"/);
  assert.match(html, /Interpretation · /);
  assert.match(html, /Spoiler-free: premise and setting only/);
  assert.match(html, /Not covered by the evidence/);
  assert.doesNotMatch(html, /javascript:/);
  assert.match(html, /href="https:\/\/anilist.co\/manga\/30002"[^>]*target="_blank"[^>]*rel="noopener noreferrer"/);
});

test("demo and excerpt-only reports are never labelled as AI", () => {
  const demo = renderToString(<ReportView report={report({ demo: true, ai_generated: false, provider: "demo" })} />);
  assert.match(demo, /Demo output/);
  assert.doesNotMatch(demo, /AI analysis/);
  const excerpts = renderToString(
    <ReportView report={report({ ai_generated: false, provider: "none", status: "excerpts_only", warnings: ["AI summaries are unavailable"] })} />,
  );
  assert.match(excerpts, /Source excerpts only/);
  assert.match(excerpts, /AI summaries are unavailable/);
  assert.doesNotMatch(excerpts, /AI analysis ·/);
});

test("full-spoiler report carries a visible spoiler flag", () => {
  const html = renderToString(<ReportView report={report({ spoiler_mode: "full", spoiler_label: "Contains spoilers" })} />);
  assert.match(html, /report--spoilers/);
  assert.match(html, /spoiler-flag--full/);
  assert.match(html, /Contains spoilers/);
});

test("rejected report explains the validation failure", () => {
  const html = renderToString(<ReportView report={report({ status: "rejected", sections: [], summary: null })} />);
  assert.match(html, /failed validation/);
});

const field = (over: Partial<Field>): Field => ({
  field: "episodes",
  value: 25,
  display: "25",
  provider: "anilist",
  source_url: "https://anilist.co/anime/33",
  source_ref: "anilist:anime:33",
  retrieved_at: "2026-10-14T10:00:00Z",
  conflict: false,
  note: null,
  observations: [],
  ...over,
});

test("FieldRow: unknown values say Unknown instead of guessing", () => {
  const html = wrap(<FieldRow name="chapters" field={undefined} />);
  assert.match(html, /Unknown/);
  const nullField = wrap(<FieldRow name="chapters" field={field({ field: "chapters", value: null, display: null })} />);
  assert.match(nullField, /Unknown/);
});

test("FieldRow: conflicts show every source's value", () => {
  const html = wrap(
    <FieldRow
      name="episodes"
      field={field({
        conflict: true,
        note: "AniList preferred for episode counts",
        observations: [
          { provider: "anilist", source_ref: "a", source_url: "https://anilist.co/anime/33", value: 25, original: 25, display: "25", retrieved_at: "", status: "selected" },
          { provider: "jikan", source_ref: "j", source_url: "https://myanimelist.net/anime/33", value: 26, original: 26, display: "26", retrieved_at: "", status: "conflicts" },
        ],
      })}
    />,
  );
  assert.match(html, /Sources disagree/);
  assert.match(html, /What each source says/);
  assert.match(html, /26/);
  assert.match(html, /MyAnimeList \(via Jikan\)/);
});

test("FieldRow formats country codes and dates", () => {
  assert.match(wrap(<FieldRow name="country" field={field({ field: "country", value: "KR", display: "KR" })} />), /South Korea/);
  assert.match(wrap(<FieldRow name="start_date" field={field({ field: "start_date", value: "1989-08-25", display: "1989-08-25" })} />), /25 Aug 1989/);
});

test("provenance marks always carry text, not just colour", () => {
  assert.match(renderToString(<SourceMark provider="kitsu" url="https://kitsu.app/anime/1" />), /Kitsu/);
  assert.match(renderToString(<UnknownMark />), /Unknown/);
  assert.match(renderToString(<ConflictMark />), /Sources disagree/);
  assert.doesNotMatch(renderToString(<SourceMark provider="x" url="javascript:1" />), /href/);
});

test("partial outages are shown, not hidden", () => {
  const html = renderToString(
    <ProviderStatusRow
      statuses={[
        { provider: "anilist", status: "ok", count: 3 },
        { provider: "kitsu", status: "error", error: { provider: "kitsu", kind: "unavailable", message: "HTTP 503" } },
      ]}
    />,
  );
  assert.match(html, /AniList/);
  assert.match(html, /Kitsu could not be reached \(HTTP 503\)/);
  assert.match(html, /answered \(3\)/);
});
