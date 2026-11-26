export function fmtNum(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toLocaleString("en-US", { maximumFractionDigits: digits, minimumFractionDigits: digits });
}

export function fmtPct(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined) return "—";
  return `${(v * 100).toFixed(digits)}%`;
}

export function fmtScore(v: number | null | undefined, digits = 3): string {
  if (v === null || v === undefined) return "—";
  return v.toFixed(digits);
}

export function fmtMs(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  if (v >= 1000) return `${(v / 1000).toFixed(2)} s`;
  return `${v < 10 ? v.toFixed(1) : Math.round(v)} ms`;
}

export function fmtBytes(n: number | null | undefined): string {
  if (!n) return "—";
  const u = ["B", "KB", "MB", "GB"];
  let i = 0;
  let v = n;
  while (v >= 1024 && i < u.length - 1) {
    v /= 1024;
    i++;
  }
  return `${v.toFixed(i ? 1 : 0)} ${u[i]}`;
}

export function fmtDate(v: string | null | undefined, withTime = true): string {
  if (!v) return "—";
  const d = new Date(v);
  return d.toLocaleString("en-GB", withTime ? { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" } : { day: "2-digit", month: "short", year: "numeric" });
}

export function timeAgo(v: string | null | undefined): string {
  if (!v) return "never";
  const s = (Date.now() - new Date(v).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

export function shortId(id: string | null | undefined, n = 8): string {
  return id ? id.replace(/-/g, "").slice(0, n) : "—";
}

export const ROLE_RANK: Record<string, number> = { viewer: 10, member: 20, admin: 30, owner: 40 };
export const atLeast = (role: string | undefined, min: string) => (ROLE_RANK[role ?? "viewer"] ?? 0) >= ROLE_RANK[min];

export const ACTION_LABEL: Record<string, string> = {
  "dataset.created": "created an evaluation dataset", "document.deleted": "deleted a document", "document.permissions_changed": "changed document permissions",
  "document.reindex": "re-indexed a document", "document.retry": "retried a failed document", "document.uploaded": "uploaded a document",
  "evaluation.started": "started an evaluation run", "experiment.created": "started an experiment", "index.build_started": "started an index build",
  "member.added": "added a member", "member.removed": "removed a member", "member.role_changed": "changed a member's role",
  "pipeline.created": "created a pipeline", "pipeline.updated": "published a new pipeline version", "source.created": "connected a source",
  "source.deleted": "deleted a source", "source.synced": "synced a source", "user.demo_login": "signed in (demo)", "user.login": "signed in",
  "user.registered": "registered", "workspace.created": "created the workspace", "workspace.renamed": "renamed the workspace",
};

/** Fill a per-day series so every day in the window appears (zero when nothing happened). */
export function padDays<T extends { date: string }>(rows: T[], days: number, zero: Omit<T, "date">): T[] {
  const by = new Map(rows.map((r) => [r.date, r]));
  const out: T[] = [];
  const today = new Date();
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(today);
    d.setUTCDate(today.getUTCDate() - i);
    const key = d.toISOString().slice(0, 10);
    out.push(by.get(key) ?? ({ ...zero, date: key } as T));
  }
  return out.map((r) => ({ ...r, date: r.date.slice(5) }));
}
