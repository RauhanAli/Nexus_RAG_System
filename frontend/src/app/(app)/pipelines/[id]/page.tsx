"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, FlaskConical, Hammer, Pencil, Search, Star } from "lucide-react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { toast } from "sonner";
import { ConfirmButton } from "@/components/nexus/confirm";
import { configDiff, StageChips } from "@/components/nexus/pipeline-bits";
import { PipelineEditor } from "@/components/nexus/pipeline-editor";
import { ErrorNote, KV, LinkButton, Loading, Mono, Notice, PageHeader, Panel, StatusBadge, Tag } from "@/components/nexus/ui";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { api } from "@/lib/api";
import { fmtDate, fmtNum } from "@/lib/format";
import { useSession, wsKey } from "@/lib/session";

const GROUPS: [string, string[]][] = [
  ["Query", ["query_rewrite"]],
  ["Dense", ["dense_enabled", "dense_top_k", "similarity_threshold"]],
  ["BM25", ["sparse_enabled", "bm25_top_k", "bm25_k1", "bm25_b"]],
  ["Fusion", ["fusion_strategy", "rrf_k", "dense_weight", "sparse_weight"]],
  ["Rerank", ["rerank_provider", "rerank_model", "rerank_top_n", "rerank_granularity", "demote_superseded"]],
  ["Context", ["final_top_k", "context_token_budget", "dedupe_threshold", "abstain_rerank_threshold", "abstain_dense_threshold"]],
  ["Generation", ["generation_provider", "generation_model", "max_output_tokens", "temperature", "extractive_min_score"]],
];

function BuildProgress({ indexId }: { indexId: string }) {
  const jobs = useQuery({ queryKey: wsKey("index-jobs", indexId), queryFn: () => api(`/ingestion/jobs?index_id=${indexId}&page_size=1`), refetchInterval: 1500 });
  const j = jobs.data?.data?.[0];
  const done = j?.stage_log?.filter((s: any) => s.stage === "index").length ?? 0;
  const total = j?.stage_log?.find((s: any) => s.detail?.documents_total)?.detail?.documents_total;
  return (
    <div className="space-y-1.5">
      <Progress value={total ? (done / total) * 100 : null} />
      <p className="text-[12px] text-ink-2">{j ? `${j.status} · ${done}${total ? ` / ${total}` : ""} documents processed` : "Starting…"}</p>
    </div>
  );
}

export default function PipelinePage() {
  const { id } = useParams<{ id: string }>();
  const params = useSearchParams();
  const router = useRouter();
  const qc = useQueryClient();
  const { can } = useSession();
  const p = useQuery({ queryKey: wsKey("pipeline", id), queryFn: () => api(`/pipelines/${id}`),
    refetchInterval: (q) => (q.state.data?.index?.status === "building" ? 2000 : false) });
  const build = useMutation({ mutationFn: () => api(`/indexes/${p.data.index.id}/build`, { method: "POST" }),
    onSuccess: () => { toast.success("Index build started"); qc.invalidateQueries(); }, onError: (e) => toast.error(e.message) });
  const makeDefault = useMutation({ mutationFn: () => api(`/pipelines/${id}/default`, { method: "POST" }),
    onSuccess: () => { toast.success("Default pipeline updated"); qc.invalidateQueries(); }, onError: (e) => toast.error(e.message) });

  if (p.isPending) return <Loading />;
  if (p.error) return <ErrorNote error={p.error} />;
  const d = p.data;
  if (params.get("edit") === "1") {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow={`Editing · currently v${d.current_version}`} title={d.name} description="Saving creates a new version. Earlier versions and the evaluation runs that used them are kept." />
        <PipelineEditor initial={d} />
      </div>
    );
  }
  const idx = d.index;
  return (
    <div className="space-y-6">
      <PageHeader eyebrow={`Pipeline · v${d.current_version}${d.is_default ? " · default" : ""}`} title={d.name} description={d.description}
        actions={
          <>
            <LinkButton size="sm" variant="outline" href={`/search?pipeline=${d.id}`} disabled={!d.usable}><Search /> Try it</LinkButton>
            <LinkButton size="sm" variant="outline" href={`/evaluation?run_pipeline=${d.id}`} disabled={!d.usable}><FlaskConical /> Evaluate</LinkButton>
            {can("member") && <LinkButton size="sm" href={`/pipelines/${d.id}?edit=1`}><Pencil /> Edit</LinkButton>}
            {can("admin") && !d.is_default && <Button size="sm" variant="outline" onClick={() => makeDefault.mutate()} disabled={!d.usable}><Star /> Make default</Button>}
            {can("admin") && !d.is_default && <ConfirmButton size="sm" variant="ghost" title="Archive this pipeline?" confirmLabel="Archive"
              description="Archived pipelines disappear from selectors. Its versions and evaluation runs are kept."
              onConfirm={async () => { await api(`/pipelines/${id}`, { method: "DELETE" }); qc.invalidateQueries(); router.push("/pipelines"); }}><Archive /> Archive</ConfirmButton>}
          </>
        } />
      {d.warnings.map((w: string) => <Notice key={w}>{w}</Notice>)}
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
        <div className="space-y-4">
          <Panel title="Stages" subtitle={d.mode}>
            <StageChips cfg={d.config} />
            <div className="mt-4 grid gap-x-8 gap-y-4 md:grid-cols-2">
              {GROUPS.map(([g, keys]) => (
                <div key={g}>
                  <div className="eyebrow mb-1.5">{g}</div>
                  <dl className="space-y-1 text-[12.5px]">
                    {keys.map((k) => (
                      <div key={k} className="flex justify-between gap-3 border-b border-dashed border-line pb-1">
                        <dt className="text-ink-2">{k.replace(/_/g, " ")}</dt>
                        <dd className="truncate font-mono text-ink">{String(d.config[k] ?? "—")}</dd>
                      </div>
                    ))}
                  </dl>
                </div>
              ))}
            </div>
          </Panel>
          <Panel title="Version history" subtitle="Each version is immutable; evaluation runs record the version they used.">
            <ol className="space-y-3">
              {d.versions.map((v: any, i: number) => {
                const diff = configDiff(d.versions[i + 1]?.config, v.config);
                return (
                  <li key={v.version} className="rounded-md border border-line p-3">
                    <div className="flex items-center gap-2 text-[13px]">
                      <Tag tone={v.version === d.current_version ? "teal" : "neutral"}>v{v.version}</Tag>
                      <span className="text-ink">{v.change_note || "—"}</span>
                      <span className="ml-auto text-[11.5px] text-ink-3">{fmtDate(v.created_at)}</span>
                    </div>
                    {diff.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1">{diff.map((x) => <Tag key={x.key} tone="amber">{x.key}: {String(x.from)} → {String(x.to)}</Tag>)}</div>
                    )}
                  </li>
                );
              })}
            </ol>
          </Panel>
        </div>
        <div className="space-y-4">
          <Panel title="Knowledge index" actions={<StatusBadge status={idx.status} />}>
            <KV items={[["Name", idx.name], ["Embedding", <Mono key="e">{idx.embedding_provider}/{idx.embedding_model}</Mono>], ["Dimensions", idx.embedding_dim],
              ["Chunking", `${idx.chunking_strategy} · ${idx.chunk_size}/${idx.chunk_overlap} tokens`], ["Chunks", fmtNum(idx.chunk_count)],
              ["Avg terms/chunk", idx.avg_chunk_terms], ["Fingerprint", <Mono key="f">{idx.fingerprint}</Mono>]]} />
            {idx.status === "building" && <div className="mt-4"><BuildProgress indexId={idx.id} /></div>}
            {idx.status !== "ready" && idx.status !== "building" && (
              <div className="mt-4 space-y-2">
                <Notice>This index has not been built. Building re-chunks and re-embeds every indexed document with these settings; the pipeline is unusable until then.</Notice>
                {can("admin") ? <Button size="sm" onClick={() => build.mutate()} disabled={build.isPending} data-testid="build-index"><Hammer /> Build index</Button>
                  : <p className="text-[12px] text-ink-3">Ask an admin to build this index.</p>}
              </div>
            )}
            {idx.error && <ErrorNote className="mt-3" error={idx.error} />}
          </Panel>
        </div>
      </div>
    </div>
  );
}
