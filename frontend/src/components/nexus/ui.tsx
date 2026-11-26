"use client";

import { AlertTriangle, CheckCircle2, CircleDashed, Info, Loader2, XCircle } from "lucide-react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function PageHeader({ eyebrow, title, description, actions }: { eyebrow?: string; title: string; description?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-4 border-b border-line pb-5 md:flex-row md:items-end md:justify-between">
      <div className="min-w-0">
        {eyebrow && <div className="eyebrow mb-2">{eyebrow}</div>}
        <h1 className="font-heading text-[26px] font-semibold leading-tight text-ink">{title}</h1>
        {description && <p className="mt-1.5 max-w-3xl text-sm leading-relaxed text-ink-2">{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Panel({ title, subtitle, actions, children, className, bodyClassName, id }: {
  title?: React.ReactNode; subtitle?: React.ReactNode; actions?: React.ReactNode; children: React.ReactNode; className?: string; bodyClassName?: string; id?: string;
}) {
  return (
    <section id={id} className={cn("rounded-lg border border-line bg-panel", className)}>
      {(title || actions) && (
        <header className="flex items-start justify-between gap-3 border-b border-line px-4 py-3">
          <div className="min-w-0">
            {title && <h2 className="font-heading text-[13.5px] font-semibold text-ink">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-ink-2">{subtitle}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={cn("p-4", bodyClassName)}>{children}</div>
    </section>
  );
}

export function Stat({ label, value, hint, tone, href }: { label: string; value: React.ReactNode; hint?: React.ReactNode; tone?: "teal" | "amber" | "danger"; href?: string }) {
  const body = (
    <div className={cn("group h-full rounded-lg border border-line bg-panel px-4 py-3.5 transition-colors", href && "hover:border-line-strong")}>
      <div className="eyebrow">{label}</div>
      <div className={cn("mt-2 font-heading text-[26px] font-semibold leading-none tabular text-ink",
        tone === "teal" && "text-teal", tone === "amber" && "text-amber", tone === "danger" && "text-danger")}>{value}</div>
      {hint && <div className="mt-2 text-xs text-ink-2">{hint}</div>}
    </div>
  );
  return href ? <Link href={href} className="block">{body}</Link> : body;
}

const STATUS: Record<string, { cls: string; icon: any; label?: string }> = {
  indexed: { cls: "text-teal bg-teal/10 border-teal/25", icon: CheckCircle2 },
  ready: { cls: "text-teal bg-teal/10 border-teal/25", icon: CheckCircle2 },
  succeeded: { cls: "text-teal bg-teal/10 border-teal/25", icon: CheckCircle2 },
  completed: { cls: "text-teal bg-teal/10 border-teal/25", icon: CheckCircle2 },
  active: { cls: "text-teal bg-teal/10 border-teal/25", icon: CheckCircle2 },
  ok: { cls: "text-teal bg-teal/10 border-teal/25", icon: CheckCircle2 },
  passed: { cls: "text-teal bg-teal/10 border-teal/25", icon: CheckCircle2 },
  processing: { cls: "text-[#7fb2ef] bg-[#338ced]/10 border-[#338ced]/30", icon: Loader2 },
  running: { cls: "text-[#7fb2ef] bg-[#338ced]/10 border-[#338ced]/30", icon: Loader2 },
  building: { cls: "text-[#7fb2ef] bg-[#338ced]/10 border-[#338ced]/30", icon: Loader2 },
  syncing: { cls: "text-[#7fb2ef] bg-[#338ced]/10 border-[#338ced]/30", icon: Loader2 },
  queued: { cls: "text-ink-2 bg-white/5 border-line", icon: CircleDashed },
  pending: { cls: "text-amber bg-amber/10 border-amber/25", icon: AlertTriangle, label: "needs build" },
  draft: { cls: "text-ink-2 bg-white/5 border-line", icon: CircleDashed },
  unconfigured: { cls: "text-ink-2 bg-white/5 border-line border-dashed", icon: Info, label: "not configured" },
  error: { cls: "text-danger bg-danger/10 border-danger/30", icon: XCircle },
  failed: { cls: "text-danger bg-danger/10 border-danger/30", icon: XCircle },
};

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  const s = STATUS[status] ?? { cls: "text-ink-2 bg-white/5 border-line", icon: CircleDashed };
  const Icon = s.icon;
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize leading-4", s.cls)}>
      <Icon className={cn("size-3", Icon === Loader2 && "animate-spin")} aria-hidden />
      {label ?? s.label ?? status.replace(/_/g, " ")}
    </span>
  );
}

export function Tag({ children, tone = "neutral", className }: { children: React.ReactNode; tone?: "neutral" | "teal" | "amber" | "danger" | "blue"; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1 rounded border px-1.5 py-px font-mono text-[10.5px] leading-4",
      tone === "neutral" && "border-line bg-white/[0.03] text-ink-2",
      tone === "teal" && "border-teal/25 bg-teal/10 text-teal",
      tone === "amber" && "border-amber/30 bg-amber/10 text-amber",
      tone === "danger" && "border-danger/30 bg-danger/10 text-danger",
      tone === "blue" && "border-[#338ced]/30 bg-[#338ced]/10 text-[#7fb2ef]", className)}>
      {children}
    </span>
  );
}

export function Mono({ children, className, title }: { children: React.ReactNode; className?: string; title?: string }) {
  return <span title={title} className={cn("font-mono text-[11.5px] text-ink-2", className)}>{children}</span>;
}

export function EmptyState({ icon: Icon, title, description, action, className }: { icon?: any; title: string; description?: React.ReactNode; action?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-col items-center justify-center rounded-lg border border-dashed border-line px-6 py-12 text-center", className)}>
      {Icon && <div className="mb-3 grid size-10 place-items-center rounded-md border border-line bg-shell-2"><Icon className="size-5 text-ink-2" /></div>}
      <div className="font-heading text-sm font-semibold text-ink">{title}</div>
      {description && <p className="mt-1 max-w-md text-[13px] leading-relaxed text-ink-2">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Loading({ label = "Loading", className }: { label?: string; className?: string }) {
  return (
    <div className={cn("flex items-center gap-2 py-10 text-sm text-ink-2", className)} role="status">
      <Loader2 className="size-4 animate-spin" /> {label}…
    </div>
  );
}

export function ErrorNote({ error, className }: { error: unknown; className?: string }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <div role="alert" className={cn("flex items-start gap-2 rounded-md border border-danger/30 bg-danger/10 px-3 py-2 text-[13px] text-danger", className)}>
      <XCircle className="mt-0.5 size-4 shrink-0" /> <span>{msg}</span>
    </div>
  );
}

export function Notice({ children, tone = "amber", className }: { children: React.ReactNode; tone?: "amber" | "teal" | "neutral"; className?: string }) {
  return (
    <div className={cn("flex items-start gap-2 rounded-md border px-3 py-2 text-[12.5px] leading-relaxed",
      tone === "amber" && "border-amber/25 bg-amber/[0.07] text-[#e8c99c]",
      tone === "teal" && "border-teal/25 bg-teal/[0.07] text-[#9fe3cf]",
      tone === "neutral" && "border-line bg-white/[0.03] text-ink-2", className)}>
      <Info className="mt-0.5 size-3.5 shrink-0" /> <div>{children}</div>
    </div>
  );
}

/** Horizontal score bar for a 0..1 value. Amber below `warnBelow`. */
export function ScoreBar({ value, warnBelow, className, label }: { value: number | null | undefined; warnBelow?: number; className?: string; label?: string }) {
  if (value === null || value === undefined) return <span className="font-mono text-[11.5px] text-ink-3">n/a</span>;
  const v = Math.max(0, Math.min(1, value));
  const warn = warnBelow !== undefined && v < warnBelow;
  return (
    <div className={cn("flex items-center gap-2", className)} aria-label={label ? `${label} ${v.toFixed(3)}` : undefined}>
      <div className="h-1.5 w-full min-w-12 overflow-hidden rounded-full bg-white/[0.06]">
        <div className={cn("h-full rounded-full", warn ? "bg-amber" : "bg-teal-deep")} style={{ width: `${v * 100}%` }} />
      </div>
      <span className="w-11 shrink-0 text-right font-mono text-[11.5px] tabular text-ink">{v.toFixed(3)}</span>
    </div>
  );
}

export function KV({ items, className }: { items: [React.ReactNode, React.ReactNode][]; className?: string }) {
  return (
    <dl className={cn("grid grid-cols-[minmax(110px,auto)_1fr] gap-x-4 gap-y-2 text-[13px]", className)}>
      {items.map(([k, v], i) => (
        <div key={i} className="contents">
          <dt className="text-ink-2">{k}</dt>
          <dd className="min-w-0 break-words text-ink">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

export function NativeSelect({ className, children, ...props }: React.ComponentProps<"select">) {
  return (
    <select
      {...props}
      className={cn("h-8 rounded-md border border-input bg-shell-2 px-2 text-[13px] text-ink outline-none focus-visible:ring-2 focus-visible:ring-ring/50 disabled:opacity-50", className)}
    >
      {children}
    </select>
  );
}

export function Field({ label, hint, children, className }: { label: string; hint?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <label className={cn("flex flex-col gap-1.5", className)}>
      <span className="text-[12px] font-medium text-ink-2">{label}</span>
      {children}
      {hint && <span className="text-[11.5px] leading-snug text-ink-3">{hint}</span>}
    </label>
  );
}

export function SampleDataBadge() {
  return <Tag tone="amber">DEMO DATA</Tag>;
}

/** A Button that navigates. Base UI buttons must be told when they render a non-<button>. */
export function LinkButton({ href, children, ...props }: Omit<React.ComponentProps<typeof Button>, "render" | "nativeButton"> & { href: string }) {
  return <Button {...props} nativeButton={false} render={<Link href={href} />}>{children}</Button>;
}
