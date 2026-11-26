"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, Boxes, FileUp, Search } from "lucide-react";
import Link from "next/link";
import { BarChartCard, STATUS_COLOR } from "@/components/nexus/charts";
import { EmptyState, ErrorNote, LinkButton, Loading, Notice, PageHeader, Panel, SampleDataBadge, Stat, StatusBadge } from "@/components/nexus/ui";
import { api } from "@/lib/api";
import { ACTION_LABEL, padDays, fmtDate, fmtMs, fmtNum, fmtScore, timeAgo } from "@/lib/format";
import { useSession, wsKey } from "@/lib/session";


export default function OverviewPage() {
  const { workspace, can } = useSession();
  const { data, isPending, error } = useQuery({ queryKey: wsKey("overview"), queryFn: () => api("/overview"), refetchInterval: 20_000 });

  if (isPending) return <Loading label="Loading overview" />;
  if (error) return <ErrorNote error={error} />;
  const k = data.kpis;
  const empty = k.documents_indexed === 0 && k.ingestion_in_progress === 0;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow={workspace.name}
        title="Overview"
        description="Health of your knowledge base: what is indexed, how it is being queried, and how retrieval quality measures up."
        actions={
          <>
            {data.is_demo_workspace && <SampleDataBadge />}
            <LinkButton variant="outline" size="sm" href="/search"><Search /> Ask a question</LinkButton>
            {can("member") && <LinkButton size="sm" href="/documents?upload=1"><FileUp /> Upload documents</LinkButton>}
          </>
        }
      />
      {data.is_demo_workspace && (
        <Notice>
          This workspace contains <strong>fictional demonstration data</strong> (Meridian Technologies). Documents, users and the labelled evaluation set were
          generated for the demo; every metric shown was computed by actually running the pipelines over them.
        </Notice>
      )}

      {empty ? (
        <EmptyState
          icon={Boxes}
          title="No documents indexed yet"
          description="Upload PDFs, Word documents, Markdown, text or CSV files, or ingest a web page. NEXUS extracts, chunks and embeds them so they can be searched and evaluated."
          action={can("member") ? <LinkButton href="/documents?upload=1"><FileUp /> Upload your first documents</LinkButton> : undefined}
        />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
            <Stat label="Documents indexed" value={fmtNum(k.documents_indexed)} hint={`${fmtNum(k.chunks)} chunks · last ${timeAgo(k.last_indexed_at)}`} href="/documents" />
            <Stat label="Active sources" value={fmtNum(k.active_sources)} href="/sources" />
            <Stat label="Ingestion failures" value={fmtNum(k.ingestion_failed)} tone={k.ingestion_failed ? "danger" : undefined}
              hint={k.ingestion_in_progress ? `${k.ingestion_in_progress} in progress` : `${fmtNum(k.ingestion_succeeded)} succeeded`} href="/documents?status=failed" />
            <Stat label="Search requests" value={fmtNum(k.search_requests)} hint={`+ ${fmtNum(k.evaluation_queries)} evaluation queries`} href="/observability" />
            <Stat label="Latency p95" value={fmtMs(k.p95_latency_ms)} hint={`avg ${fmtMs(k.avg_latency_ms)} · end-to-end`} href="/observability" />
            <Stat label="Latest eval · MRR@10" value={fmtScore(data.latest_evaluation?.["mrr@10"])} tone="teal"
              hint={data.latest_evaluation ? `Hit@5 ${fmtScore(data.latest_evaluation["hit@5"])} · ${timeAgo(data.latest_evaluation.finished_at)}` : "No runs yet"}
              href={data.latest_evaluation ? `/evaluation/runs/${data.latest_evaluation.id}` : "/evaluation"} />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <BarChartCard
              title="Query volume"
              subtitle="Requests per day, last 14 days · interactive vs. evaluation-driven"
              data={padDays(data.search_series, 14, { interactive: 0, evaluation: 0 })}
              xKey="date"
              xLabel="Date"
              series={[{ key: "interactive", label: "Interactive" }, { key: "evaluation", label: "Evaluation" }]}
              stacked
            />
            <BarChartCard
              title="Ingestion activity"
              subtitle="Ingestion jobs per day · succeeded vs. failed"
              data={padDays(data.ingestion_series, 14, { succeeded: 0, failed: 0 })}
              xKey="date"
              xLabel="Date"
              series={[{ key: "succeeded", label: "Succeeded", color: STATUS_COLOR.good }, { key: "failed", label: "Failed", color: STATUS_COLOR.bad }]}
              stacked
            />
            <BarChartCard
              title="End-to-end latency distribution"
              subtitle="Search requests (interactive + evaluation), last 7 days"
              data={data.latency_histogram}
              xKey="bucket"
              xLabel="Latency"
              series={[{ key: "count", label: "Requests" }]}
            />
            <BarChartCard
              title="Documents by type"
              subtitle="Indexed and pending documents"
              data={data.documents_by_type.map((r: any) => ({ ...r, type: r.type.toUpperCase() }))}
              xKey="type"
              xLabel="Type"
              series={[{ key: "count", label: "Documents" }]}
              horizontal
              height={Math.max(140, data.documents_by_type.length * 30)}
            />
          </div>
        </>
      )}

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
        <Panel title="Ingestion status" subtitle="All jobs in this workspace">
          {data.ingestion_status.length === 0 ? (
            <p className="text-[13px] text-ink-2">No ingestion jobs yet.</p>
          ) : (
            <ul className="space-y-2">
              {data.ingestion_status.map((s: any) => (
                <li key={s.status} className="flex items-center justify-between">
                  <StatusBadge status={s.status} />
                  <span className="font-mono text-[13px] tabular text-ink">{fmtNum(s.count)}</span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel title="Recent activity" subtitle="From the workspace audit log" actions={can("admin") ? <Link href="/team#audit" className="text-[12px] text-teal hover:underline">Audit log</Link> : undefined}>
          {data.recent_activity.length === 0 ? (
            <p className="text-[13px] text-ink-2">No activity recorded yet.</p>
          ) : (
            <ul className="divide-y divide-line">
              {data.recent_activity.slice(0, 8).map((e: any) => (
                <li key={e.id} className="flex items-start gap-3 py-2 first:pt-0 last:pb-0">
                  <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-ink-3" />
                  <div className="min-w-0 flex-1 text-[13px]">
                    <span className="text-ink">{e.actor ?? "System"}</span>{" "}
                    <span className="text-ink-2">{ACTION_LABEL[e.action] ?? e.action}</span>
                    {e.details?.filename && <span className="text-ink"> · {e.details.filename}</span>}
                    {e.details?.name && <span className="text-ink"> · {e.details.name}</span>}
                  </div>
                  <span className="shrink-0 text-[11.5px] text-ink-3" title={fmtDate(e.created_at)}>{timeAgo(e.created_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
      <p className="flex items-center gap-1 text-[11.5px] text-ink-3">
        Latency and volume are measured from persisted retrieval requests; see <Link href="/observability" className="inline-flex items-center text-ink-2 hover:text-ink">Observability <ArrowUpRight className="size-3" /></Link>
      </p>
    </div>
  );
}
