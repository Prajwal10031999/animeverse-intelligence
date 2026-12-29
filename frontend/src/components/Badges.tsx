import { statusLabel } from "../lib/format.ts";

const STATUS_GLYPH: Record<string, string> = {
  releasing: "●",
  completed: "■",
  announced: "◆",
  hiatus: "‖",
  cancelled: "✕",
  unknown: "?",
};

export function StatusBadge({ status }: { status: string | null | undefined }) {
  const s = (status || "unknown").toLowerCase();
  const key = { finished: "completed", not_yet_released: "announced" }[s] ?? s;
  return (
    <span className={`badge badge--status badge--${key}`}>
      <span aria-hidden="true">{STATUS_GLYPH[key] ?? "?"}</span> {statusLabel(key)}
    </span>
  );
}

export function TypeBadge({ label, anime }: { label: string; anime?: boolean }) {
  return <span className={`badge badge--type${anime ? " badge--anime" : ""}`}>{label}</span>;
}

export function Chip({ children }: { children: React.ReactNode }) {
  return <span className="chip">{children}</span>;
}
