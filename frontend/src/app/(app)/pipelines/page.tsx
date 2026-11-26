"use client";

import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Plus, Workflow } from "lucide-react";
import Link from "next/link";
import { EmptyState, ErrorNote, LinkButton, Loading, PageHeader, Panel, StatusBadge, Tag } from "@/components/nexus/ui";
import { StageChips } from "@/components/nexus/pipeline-bits";
import { api } from "@/lib/api";
import { fmtNum, timeAgo } from "@/lib/format";
import { useSession, wsKey } from "@/lib/session";
import { cn } from "@/lib/utils";

export default function PipelinesPage() {
  const { can } = useSession();
  const pipelines = useQuery({ queryKey: wsKey("pipelines"), queryFn: () => api("/pipelines") });
  const indexes = useQuery({ queryKey: wsKey("indexes"), queryFn: () => api("/indexes"),
    refetchInterval: (q) => (q.state.data?.data?.some((i: any) => i.status === "building") ? 2500 : false) });

  return (
    <div className="space-y-6">
      <PageHeader title="Retrieval Pipelines"
        description="A pipeline is a versioned retrieval configuration: how queries are processed, which retrievers run, how results are fused and reranked, and how answers are generated. Every change creates a new version so evaluations stay reproducible."
        actions={can("member") && <LinkButton size="sm" href="/pipelines/new"><Plus /> New pipeline</LinkButton>} />
      {pipelines.isPending ? <Loading /> : pipelines.error ? <ErrorNote error={pipelines.error} /> : pipelines.data.data.length === 0 ? (
        <EmptyState icon={Workflow} title="No pipelines" />
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">
          {pipelines.data.data.map((p: any) => (
            <Link key={p.id} href={`/pipelines/${p.id}`} className={cn("group rounded-lg border bg-panel p-4 transition-colors hover:border-line-strong", p.is_default ? "border-teal/30" : "border-line")}>
              <div className="flex items-start gap-2">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="truncate font-heading text-[14.5px] font-semibold text-ink group-hover:text-teal">{p.name}</span>
                    {p.is_default && <Tag tone="teal">default</Tag>}
                  </div>
                  <p className="mt-0.5 line-clamp-2 text-[12.5px] text-ink-2">{p.description || p.mode}</p>
                </div>
                <span className="shrink-0 font-mono text-[11.5px] text-ink-3">v{p.current_version}</span>
              </div>
              <div className="mt-3"><StageChips cfg={p.config} /></div>
              <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line pt-2.5 text-[11.5px] text-ink-3">
                <span>Index <span className="font-mono text-ink-2">{p.index.name}</span></span>
                <StatusBadge status={p.index.status} />
                <span className="ml-auto">updated {timeAgo(p.updated_at)}</span>
              </div>
              {p.warnings.length > 0 && (
                <div className="mt-2 space-y-0.5">{p.warnings.map((w: string) => <p key={w} className="flex items-center gap-1.5 text-[11.5px] text-amber"><AlertTriangle className="size-3" /> {w}</p>)}</div>
              )}
            </Link>
          ))}
        </div>
      )}
      <Panel title="Knowledge indexes" subtitle="Immutable chunking + embedding configurations. Pipelines point at one index; several pipelines can share it.">
        <div className="scroll-thin overflow-x-auto">
          <table className="w-full min-w-[680px] text-[13px]">
            <thead><tr className="border-b border-line text-left text-[11.5px] text-ink-3">
              <th className="py-2 pr-3 font-medium">Index</th><th className="px-3 py-2 font-medium">Embedding</th><th className="px-3 py-2 text-right font-medium">Chunk / overlap</th>
              <th className="px-3 py-2 text-right font-medium">Chunks</th><th className="px-3 py-2 text-right font-medium">Avg terms</th><th className="py-2 pl-3 font-medium">Status</th>
            </tr></thead>
            <tbody>
              {indexes.data?.data.map((i: any) => (
                <tr key={i.id} className="border-b border-line last:border-0">
                  <td className="py-2 pr-3"><span className="text-ink">{i.name}</span> {i.is_default && <Tag tone="teal">default</Tag>}<div className="font-mono text-[10.5px] text-ink-3">{i.fingerprint}</div></td>
                  <td className="px-3 py-2 font-mono text-[12px] text-ink-2">{i.embedding_provider}/{i.embedding_model.split("/").pop()} · {i.embedding_dim}d</td>
                  <td className="px-3 py-2 text-right font-mono tabular text-ink">{i.chunk_size} / {i.chunk_overlap}</td>
                  <td className="px-3 py-2 text-right font-mono tabular text-ink">{fmtNum(i.chunk_count)}</td>
                  <td className="px-3 py-2 text-right font-mono tabular text-ink-2">{i.avg_chunk_terms}</td>
                  <td className="py-2 pl-3"><StatusBadge status={i.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
