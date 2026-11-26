"use client";

import { useQuery } from "@tanstack/react-query";
import { Activity } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { BarChartCard } from "@/components/nexus/charts";
import { Pager } from "@/components/nexus/documents-table";
import { EmptyState, ErrorNote, Loading, NativeSelect, PageHeader, Panel, Stat, StatusBadge, Tag } from "@/components/nexus/ui";
import { api } from "@/lib/api";
import { fmtMs, fmtNum, fmtPct, timeAgo } from "@/lib/format";
import { useSession, wsKey } from "@/lib/session";

const ORDER = ["query.process", "query.embed", "retrieve.dense", "retrieve.sparse", "retrieve.fusion", "retrieve.rerank", "context.assemble", "generate.answer", "citations.verify"];

export default function ObservabilityPage() {
  const { can } = useSession();
  const [hours, setHours] = useState(168);
  const [name, setName] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const summary = useQuery({ queryKey: wsKey("obs-summary", hours), queryFn: () => api(`/observability/summary?hours=${hours}`) });
  const qs = new URLSearchParams({ hours: String(hours), page: String(page), page_size: "20" });
  if (name) qs.set("name", name);
  if (status) qs.set("status", status);
  const traces = useQuery({ queryKey: wsKey("traces", qs.toString()), queryFn: () => api(`/observability/traces?${qs}`), placeholderData: (p) => p });

  const s = summary.data;
  const stages = (s?.stages ?? []).filter((x: any) => ORDER.includes(x.name)).sort((a: any, b: any) => ORDER.indexOf(a.name) - ORDER.indexOf(b.name));
  const reqTotal = (s?.requests ?? []).reduce((a: number, r: any) => a + r.count, 0);

  return (
    <div className="space-y-6">
      <PageHeader title="Observability"
        description={<>Every search, evaluation case and ingestion job is traced with OpenTelemetry. Spans are stored in PostgreSQL for this UI and can also be exported over OTLP. {!can("admin") && "You see your own searches and ingestion of documents you can access."}</>}
        actions={
          <NativeSelect aria-label="Time window" value={hours} onChange={(e) => { setHours(Number(e.target.value)); setPage(1); }}>
            <option value={24}>Last 24 hours</option><option value={168}>Last 7 days</option><option value={720}>Last 30 days</option>
          </NativeSelect>
        } />
      {summary.isPending ? <Loading /> : summary.error ? <ErrorNote error={summary.error} /> : (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Traces" value={fmtNum(s.traces.total)} hint={`${fmtNum(s.traces.errors)} with errors`} />
            <Stat label="Error rate" value={fmtPct(s.traces.error_rate)} tone={s.traces.error_rate > 0.01 ? "danger" : undefined} />
            <Stat label="Search requests" value={fmtNum(reqTotal)} hint={(s.requests ?? []).map((r: any) => `${r.count} ${r.origin}`).join(" · ")} />
            <Stat label="Est. provider cost" value={`$${(s.requests ?? []).reduce((a: number, r: any) => a + (r.estimated_cost_usd ?? 0), 0).toFixed(4)}`} hint="from recorded token usage" />
          </div>
          <div className="grid gap-4 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
            <BarChartCard title="Retrieval stage latency" subtitle="Average and p95 per stage, from spans"
              data={stages.map((x: any) => ({ stage: x.name, avg: Math.round(x.avg_ms * 10) / 10, p95: Math.round(x.p95_ms * 10) / 10 }))}
              xKey="stage" xLabel="Stage" series={[{ key: "avg", label: "Average" }, { key: "p95", label: "p95" }]} horizontal height={stages.length * 40 + 40}
              fmt={(v) => (v == null ? "—" : `${v} ms`)} />
            <div className="space-y-4">
              <Panel title="Requests by origin" bodyClassName="p-0">
                <table className="w-full text-[12.5px]">
                  <thead><tr className="border-b border-line text-left text-[11px] text-ink-3"><th className="py-2 pl-4 font-medium">Origin</th><th className="px-3 py-2 text-right font-medium">Count</th>
                    <th className="px-3 py-2 text-right font-medium">Avg</th><th className="px-3 py-2 text-right font-medium">p95</th><th className="py-2 pr-4 text-right font-medium">Tokens</th></tr></thead>
                  <tbody>{s.requests.map((r: any) => (
                    <tr key={r.origin} className="border-b border-line last:border-0"><td className="py-1.5 pl-4 text-ink">{r.origin}</td><td className="px-3 py-1.5 text-right font-mono">{fmtNum(r.count)}</td>
                      <td className="px-3 py-1.5 text-right font-mono">{fmtMs(r.avg_ms)}</td><td className="px-3 py-1.5 text-right font-mono">{fmtMs(r.p95_ms)}</td>
                      <td className="py-1.5 pr-4 text-right font-mono text-ink-2">{fmtNum(r.prompt_tokens + r.completion_tokens + r.embedding_tokens)}</td></tr>
                  ))}</tbody>
                </table>
              </Panel>
              <Panel title="Model & provider calls" bodyClassName="p-0">
                <table className="w-full text-[12.5px]">
                  <thead><tr className="border-b border-line text-left text-[11px] text-ink-3"><th className="py-2 pl-4 font-medium">Provider / model</th><th className="px-3 py-2 font-medium">Operation</th>
                    <th className="px-3 py-2 text-right font-medium">Calls</th><th className="py-2 pr-4 text-right font-medium">Avg</th></tr></thead>
                  <tbody>{s.providers.map((p: any) => (
                    <tr key={p.provider + p.model + p.operation} className="border-b border-line last:border-0">
                      <td className="py-1.5 pl-4"><span className="text-ink">{p.provider}</span> <span className="font-mono text-[11px] text-ink-3">{p.model?.split("/").pop()}</span></td>
                      <td className="px-3 py-1.5 font-mono text-[11.5px] text-ink-2">{p.operation}</td><td className="px-3 py-1.5 text-right font-mono">{fmtNum(p.calls)}</td>
                      <td className="py-1.5 pr-4 text-right font-mono">{fmtMs(p.avg_ms)}</td></tr>
                  ))}</tbody>
                </table>
              </Panel>
            </div>
          </div>
          {s.ingestion.recent_failures.length > 0 && (
            <Panel title="Recent ingestion failures">
              <ul className="space-y-1.5 text-[12.5px]">{s.ingestion.recent_failures.map((f: any) => (
                <li key={f.id} className="flex flex-wrap items-center gap-2"><StatusBadge status="failed" /><Tag>{f.kind} · {f.stage}</Tag>
                  {f.document_id && <Link href={`/documents/${f.document_id}`} className="text-teal hover:underline">document</Link>}
                  <span className="text-danger">{f.error}</span>{f.trace_id && <Link href={`/observability/traces/${f.trace_id}`} className="ml-auto font-mono text-[11px] text-ink-2 hover:text-teal">trace</Link>}</li>
              ))}</ul>
            </Panel>
          )}
        </>
      )}
      <Panel title="Traces" bodyClassName="p-0" actions={
        <div className="flex gap-2">
          <NativeSelect aria-label="Trace type" value={name} onChange={(e) => { setName(e.target.value); setPage(1); }}>
            <option value="">All types</option><option value="search.request">search.request</option><option value="ingest.document">ingest.document</option><option value="ingest.build_index">ingest.build_index</option>
          </NativeSelect>
          <NativeSelect aria-label="Status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            <option value="">Any status</option><option value="ok">ok</option><option value="error">error</option>
          </NativeSelect>
        </div>}>
        {traces.isPending ? <Loading className="px-4" /> : traces.data.data.length === 0 ? <EmptyState className="m-4" icon={Activity} title="No traces in this window" /> : (
          <div className="px-4 pb-3">
            <div className="scroll-thin overflow-x-auto">
              <table className="w-full min-w-[760px] text-[13px]">
                <thead><tr className="border-b border-line text-left text-[11.5px] text-ink-3"><th className="py-2 pr-3 font-medium">Trace</th><th className="px-3 py-2 font-medium">Root span</th>
                  <th className="px-3 py-2 font-medium">Detail</th><th className="px-3 py-2 text-right font-medium">Spans</th><th className="px-3 py-2 text-right font-medium">Duration</th>
                  <th className="px-3 py-2 font-medium">Status</th><th className="py-2 pl-3 text-right font-medium">When</th></tr></thead>
                <tbody>{traces.data.data.map((t: any) => (
                  <tr key={t.trace_id} className="border-b border-line last:border-0 hover:bg-white/[0.02]">
                    <td className="py-2 pr-3"><Link href={`/observability/traces/${t.trace_id}`} className="font-mono text-[12px] text-teal hover:underline">{t.trace_id.slice(0, 16)}</Link></td>
                    <td className="px-3 py-2 font-mono text-[12px] text-ink">{t.name}</td>
                    <td className="max-w-[260px] truncate px-3 py-2 text-[12px] text-ink-2">{t.attributes?.origin ? <Tag>{t.attributes.origin}</Tag> : null} {t.attributes?.documents != null && `${t.attributes.documents} documents`}{t.attributes?.attempt != null && `attempt ${t.attributes.attempt}`}</td>
                    <td className="px-3 py-2 text-right font-mono text-ink-2">{t.span_count}</td>
                    <td className="px-3 py-2 text-right font-mono text-ink">{fmtMs(t.duration_ms)}</td>
                    <td className="px-3 py-2"><StatusBadge status={t.status === "ok" ? "ok" : "error"} /></td>
                    <td className="py-2 pl-3 text-right text-[12px] text-ink-2">{timeAgo(t.start_time)}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
            <Pager meta={traces.data.meta} onPage={setPage} />
          </div>
        )}
      </Panel>
    </div>
  );
}
