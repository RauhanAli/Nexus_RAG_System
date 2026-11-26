"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMemo, useState } from "react";
import { ErrorNote, KV, Loading, Mono, PageHeader, Panel, StatusBadge, Tag } from "@/components/nexus/ui";
import { api } from "@/lib/api";
import { fmtDate, fmtMs } from "@/lib/format";
import { wsKey } from "@/lib/session";
import { cn } from "@/lib/utils";

type Span = { span_id: string; parent_span_id: string | null; name: string; status: string; status_message: string | null; start_time: string; end_time: string; duration_ms: number; attributes: Record<string, any>; events: any[] };

function color(name: string) {
  if (name.startsWith("retrieve")) return "#338CED";
  if (name.startsWith("generate") || name.startsWith("citations")) return "#CB8A26";
  if (name.startsWith("ingest")) return "#8C7FE8";
  return "#16A985";
}

export default function TracePage() {
  const { id } = useParams<{ id: string }>();
  const q = useQuery({ queryKey: wsKey("trace", id), queryFn: () => api(`/observability/traces/${id}`) });
  const [sel, setSel] = useState<string | null>(null);
  const rows = useMemo(() => {
    const spans: Span[] = q.data?.spans ?? [];
    const kids = new Map<string | null, Span[]>();
    for (const s of spans) kids.set(s.parent_span_id, [...(kids.get(s.parent_span_id) ?? []), s]);
    const ids = new Set(spans.map((s) => s.span_id));
    const out: { s: Span; depth: number }[] = [];
    const walk = (p: string | null, d: number) => (kids.get(p) ?? []).sort((a, b) => a.start_time.localeCompare(b.start_time)).forEach((s) => { out.push({ s, depth: d }); walk(s.span_id, d + 1); });
    walk(null, 0);
    // Orphans (parent not stored) are shown at the root.
    spans.filter((s) => s.parent_span_id && !ids.has(s.parent_span_id) && !out.some((o) => o.s === s)).forEach((s) => { out.push({ s, depth: 0 }); walk(s.span_id, 1); });
    return out;
  }, [q.data]);

  if (q.isPending) return <Loading />;
  if (q.error) return <ErrorNote error={q.error} />;
  const t0 = Math.min(...rows.map((r) => new Date(r.s.start_time).getTime()));
  const t1 = Math.max(...rows.map((r) => new Date(r.s.end_time).getTime()));
  const total = Math.max(1, t1 - t0);
  const selected = rows.find((r) => r.s.span_id === sel)?.s ?? rows[0]?.s;
  const req = q.data.request, job = q.data.ingestion_job;

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="OpenTelemetry trace" title={rows[0]?.s.name ?? "Trace"} description={<Mono>{id}</Mono>} actions={<StatusBadge status={rows.some((r) => r.s.status === "error") ? "error" : "ok"} />} />
      {req && (
        <Panel title="Search request" actions={req.origin === "playground" ? <Link className="text-[12px] text-teal hover:underline" href={`/search?id=${req.id}`}>Open in playground</Link> : <Tag>{req.origin}</Tag>}>
          <p className="text-[14px] text-ink">“{req.query}”</p>
          {req.rewritten_query && req.rewritten_query !== req.query && <p className="mt-1 text-[12px] text-ink-3">rewritten: <span className="font-mono">{req.rewritten_query}</span></p>}
          {req.answer && <p className="mt-2 line-clamp-3 text-[13px] text-ink-2">{req.answer.abstained ? <Tag tone="amber">abstained</Tag> : null} {req.answer.text}</p>}
          <p className="mt-2 text-[11.5px] text-ink-3">{req.retrieved_chunk_ids.length} chunks in context · {fmtMs(req.latency_ms)} end-to-end</p>
        </Panel>
      )}
      {job && (
        <Panel title="Ingestion job" actions={<StatusBadge status={job.status} />}>
          <p className="text-[13px] text-ink-2">{job.kind}{job.document_id && <> · <Link href={`/documents/${job.document_id}`} className="text-teal hover:underline">document</Link></>}</p>
          {job.error && <ErrorNote className="mt-2" error={job.error} />}
        </Panel>
      )}
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
        <Panel title="Waterfall" subtitle={`${rows.length} spans · ${fmtMs(total)} total`} bodyClassName="p-0">
          <div className="scroll-thin overflow-x-auto">
            <div className="min-w-[640px]">
              <div className="grid grid-cols-[260px_1fr_80px] border-b border-line px-4 py-1.5 text-[11px] text-ink-3"><span>Span</span><span className="flex justify-between"><span>0 ms</span><span>{fmtMs(total)}</span></span><span className="text-right">Duration</span></div>
              {rows.map(({ s, depth }) => {
                const left = ((new Date(s.start_time).getTime() - t0) / total) * 100;
                const width = Math.max(0.4, (s.duration_ms / total) * 100);
                return (
                  <button key={s.span_id} onClick={() => setSel(s.span_id)}
                    className={cn("grid w-full grid-cols-[260px_1fr_80px] items-center px-4 py-1.5 text-left text-[12px] hover:bg-white/[0.03]", selected?.span_id === s.span_id && "bg-white/[0.05]")}>
                    <span className="truncate font-mono text-ink" style={{ paddingLeft: depth * 14 }}>{s.status === "error" && <span className="mr-1 text-danger">●</span>}{s.name}</span>
                    <span className="relative h-3.5"><span className="absolute top-0 h-full rounded-[3px]" style={{ left: `${left}%`, width: `${width}%`, background: color(s.name) }} /></span>
                    <span className="text-right font-mono tabular text-ink-2">{fmtMs(s.duration_ms)}</span>
                  </button>
                );
              })}
            </div>
          </div>
          <div className="flex flex-wrap gap-4 border-t border-line px-4 py-2 text-[11px] text-ink-2">
            {[["Query / context", "#16A985"], ["Retrieval", "#338CED"], ["Generation", "#CB8A26"], ["Ingestion", "#8C7FE8"]].map(([l, c]) => (
              <span key={l} className="flex items-center gap-1.5"><span className="size-2.5 rounded-[3px]" style={{ background: c }} />{l}</span>
            ))}
          </div>
        </Panel>
        {selected && (
          <Panel title={<span className="font-mono">{selected.name}</span>} subtitle={`${fmtMs(selected.duration_ms)} · ${fmtDate(selected.start_time)}`}>
            <KV items={[["Span ID", <Mono key="s">{selected.span_id}</Mono>], ["Parent", <Mono key="p">{selected.parent_span_id ?? "—"}</Mono>], ["Status", selected.status + (selected.status_message ? ` — ${selected.status_message}` : "")],
              ...Object.entries(selected.attributes ?? {}).map(([k, v]) => [k, <Mono key={k} className="break-all text-ink">{Array.isArray(v) ? `[${v.length}] ${v.slice(0, 3).join(", ")}${v.length > 3 ? "…" : ""}` : String(v)}</Mono>] as [string, React.ReactNode])]} />
            {selected.events?.length > 0 && (
              <div className="mt-3"><div className="eyebrow mb-1">Events</div>
                {selected.events.map((e: any, i: number) => <div key={i} className="font-mono text-[11.5px] text-ink-2">{e.name} {e.attributes && JSON.stringify(e.attributes)}</div>)}</div>
            )}
          </Panel>
        )}
      </div>
    </div>
  );
}
