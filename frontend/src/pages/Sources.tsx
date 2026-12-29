import { useEffect, useState } from "react";
import { ErrorState, Notice, Skeleton } from "../components/States.tsx";
import { api, type ApiError } from "../lib/api.ts";
import { formatTimestamp, providerName, safeHref } from "../lib/format.ts";
import type { LlmStatus, SourceInfo } from "../lib/types.ts";
import { useAsync } from "../lib/useAsync.ts";

const STATE_TEXT: Record<string, { label: string; glyph: string }> = {
  connected_verified: { label: "Connected and verified", glyph: "●" },
  configured_not_verified: { label: "Configured, not yet verified", glyph: "○" },
  temporarily_unavailable: { label: "Temporarily unavailable", glyph: "▲" },
  missing_credentials: { label: "Missing credentials or setting", glyph: "◇" },
  disabled: { label: "Disabled", glyph: "–" },
  not_implemented: { label: "Not implemented", glyph: "·" },
  demo: { label: "Demo mode — not AI", glyph: "◌" },
};

export function StateBadge({ state }: { state: string }) {
  const s = STATE_TEXT[state] ?? { label: state, glyph: "?" };
  return (
    <span className={`state state--${state}`}>
      <span aria-hidden="true">{s.glyph}</span> {s.label}
    </span>
  );
}

function SourceCard({ s, onChanged }: { s: SourceInfo & { mcp?: { running: boolean; tools: string[]; last_error: string | null } }; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const configurable = s.state !== "not_implemented";
  const policy = safeHref(s.policy_url);
  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setErr(null);
    try {
      await fn();
      onChanged();
    } catch (e) {
      setErr((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <li className="srccard">
      <div className="srccard__head">
        <h2 className="srccard__name">{s.name}</h2>
        <StateBadge state={s.state} />
      </div>
      {s.detail && <p className="small srccard__detail">{s.detail}</p>}
      <dl className="srccard__meta xsmall">
        <div>
          <dt>Connection</dt>
          <dd>
            {s.kind === "mcp" ? "Our Wikipedia MCP server (stdio)" : s.kind.toUpperCase()} {s.base_url ? `· ${s.base_url}` : ""}
          </dd>
        </div>
        <div>
          <dt>Authentication</dt>
          <dd>{s.auth}</dd>
        </div>
        {s.rate_limit && (
          <div>
            <dt>Rate limit</dt>
            <dd>{s.rate_limit}</dd>
          </div>
        )}
        <div>
          <dt>Last checked</dt>
          <dd>
            {formatTimestamp(s.checked_at) ?? "Never"}
            {s.latency_ms != null ? ` · ${s.latency_ms} ms` : ""}
          </dd>
        </div>
        {s.mcp && (
          <div>
            <dt>MCP server</dt>
            <dd>
              {s.mcp.running ? "running" : "not running"}
              {s.mcp.tools.length ? ` · tools: ${s.mcp.tools.join(", ")}` : ""}
              {s.mcp.last_error ? ` · last error: ${s.mcp.last_error}` : ""}
            </dd>
          </div>
        )}
      </dl>
      <p className="xsmall muted">
        {s.attribution}
        {!s.official && s.id === "jikan" ? " Unofficial API." : ""}
        {policy && (
          <>
            {" "}
            <a href={policy} target="_blank" rel="noopener noreferrer">
              Terms / policy
            </a>
          </>
        )}
      </p>
      {s.notes.length > 0 && (
        <ul className="xsmall muted srccard__notes">
          {s.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}
      {configurable && (
        <div className="srccard__actions">
          <label className="switch small">
            <input type="checkbox" checked={s.enabled} disabled={busy} onChange={(e) => run(() => api.setSourceEnabled(s.id, e.target.checked))} />
            <span>{s.enabled ? "Enabled" : "Disabled"}</span>
          </label>
          <button type="button" className="btn btn--ghost small" disabled={busy || !s.enabled} onClick={() => run(() => api.checkSource(s.id))}>
            {busy ? "Checking…" : "Check connection now"}
          </button>
        </div>
      )}
      {err && (
        <p className="small error-text" role="alert">
          {err}
        </p>
      )}
    </li>
  );
}

function LlmCard({ llm, onChecked }: { llm: LlmStatus; onChecked: (l: LlmStatus) => void }) {
  const [busy, setBusy] = useState(false);
  return (
    <section className="panel llm-panel" aria-labelledby="llm-h">
      <div className="srccard__head">
        <h2 id="llm-h" className="srccard__name">
          AI summaries
        </h2>
        <StateBadge state={llm.state ?? (llm.available ? "configured_not_verified" : "missing_credentials")} />
      </div>
      <p className="small">
        Provider: <strong>{llm.provider === "none" ? "none configured" : providerName(llm.provider)}</strong>
        {llm.model ? ` · model ${llm.model}` : ""}
      </p>
      {llm.detail && <p className="small muted">{llm.detail}</p>}
      {!llm.available && (
        <Notice tone="info">
          <p className="small">
            Without an AI provider, reports show verbatim source excerpts with citations. To enable AI summaries, set{" "}
            <code>LLM_PROVIDER</code> in the <code>.env</code> file (free local option: <code>ollama</code>; paid:{" "}
            <code>anthropic</code> with your own API key), then restart. See README → “AI summaries”.
          </p>
        </Notice>
      )}
      {llm.available && (
        <button
          type="button"
          className="btn btn--ghost small"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            try {
              onChecked(await api.llmStatus(true));
            } finally {
              setBusy(false);
            }
          }}
        >
          {busy ? "Testing…" : "Send a test request"}
        </button>
      )}
    </section>
  );
}

export function SourcesPage() {
  const res = useAsync(() => api.sources(), []);
  const stats = useAsync(() => api.stats(), []);
  const [llm, setLlm] = useState<LlmStatus | null>(null);

  useEffect(() => {
    document.title = "Sources & settings · AnimeVerse";
  }, []);
  useEffect(() => {
    if (res.data) setLlm(res.data.llm);
  }, [res.data]);

  return (
    <div className="page sources-page">
      <h1>Sources &amp; settings</h1>
      <p className="muted">
        A source shows “Connected and verified” only after a real request to it has succeeded from this computer.
        Having it configured is not enough.
      </p>
      {res.loading && !res.data ? (
        <Skeleton lines={6} />
      ) : res.error ? (
        <ErrorState error={res.error} onRetry={res.reload} />
      ) : res.data ? (
        <>
          {llm && <LlmCard llm={llm} onChecked={setLlm} />}
          <ul className="srcgrid">
            {res.data.sources.map((s) => (
              <SourceCard key={s.id} s={s} onChanged={res.reload} />
            ))}
          </ul>
          <details className="block-details">
            <summary>What the states mean</summary>
            <dl className="legend">
              {Object.entries(res.data.states_legend).map(([k, v]) => (
                <div key={k}>
                  <dt>
                    <StateBadge state={k} />
                  </dt>
                  <dd className="small">{v}</dd>
                </div>
              ))}
            </dl>
          </details>
        </>
      ) : null}
      {stats.data && (
        <section className="panel" aria-labelledby="db-h">
          <h2 id="db-h" className="section-title">
            Local database
          </h2>
          <p className="small">
            File: <code>{stats.data.database_path}</code>
          </p>
          <ul className="statlist small">
            {Object.entries(stats.data.counts).map(([k, v]) => (
              <li key={k}>
                <strong>{v}</strong> {k.replace(/_/g, " ")}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
