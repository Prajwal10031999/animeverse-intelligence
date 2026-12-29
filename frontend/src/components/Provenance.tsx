// Provenance marks: the visual language for "where did this come from?".
//   source  – solid square + provider name, links to the exact record   (verified source data)
//   ai      – hatched square + "AI analysis"                           (generated, not a source)
//   unknown – dotted square + "Unknown"                                (no source reports a value)
//   conflict– yellow tab + "Sources disagree"
// Every mark carries text, so meaning never depends on colour alone.
import { providerName, safeHref } from "../lib/format.ts";

export function SourceMark({ provider, url, label }: { provider: string | null; url?: string | null; label?: string }) {
  const name = label ?? providerName(provider);
  const href = safeHref(url);
  const inner = (
    <>
      <span className="pv__glyph" aria-hidden="true" />
      <span className="pv__text">{name}</span>
    </>
  );
  return href ? (
    <a className="pv pv--source" href={href} target="_blank" rel="noopener noreferrer" title={`Source: ${name} (opens the original record)`}>
      {inner}
      <span className="visually-hidden"> (source, opens in a new tab)</span>
    </a>
  ) : (
    <span className="pv pv--source" title={`Source: ${name}`}>
      {inner}
    </span>
  );
}

export function AiMark({ label = "AI analysis" }: { label?: string }) {
  return (
    <span className="pv pv--ai" title="Written by a language model from the cited sources. Not a source itself.">
      <span className="pv__glyph" aria-hidden="true" />
      <span className="pv__text">{label}</span>
    </span>
  );
}

export function DemoMark() {
  return (
    <span className="pv pv--demo" title="Deterministic demo output for testing the interface. Not research.">
      <span className="pv__glyph" aria-hidden="true" />
      <span className="pv__text">Demo output</span>
    </span>
  );
}

export function UnknownMark({ note }: { note?: string | null }) {
  return (
    <span className="pv pv--unknown" title={note ?? "No connected source reports this value."}>
      <span className="pv__glyph" aria-hidden="true" />
      <span className="pv__text">Unknown</span>
    </span>
  );
}

export function ConflictMark({ note }: { note?: string | null }) {
  return (
    <span className="pv pv--conflict" title={note ?? "Sources report different values."}>
      <span className="pv__glyph" aria-hidden="true" />
      <span className="pv__text">Sources disagree</span>
    </span>
  );
}

export function ProvenanceKey() {
  return (
    <div className="pv-key" aria-label="How to read source marks">
      <SourceMark provider={null} label="From a source" />
      <AiMark />
      <UnknownMark />
      <ConflictMark />
    </div>
  );
}
