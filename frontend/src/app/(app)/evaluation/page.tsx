"use client";

import { useQuery } from "@tanstack/react-query";
import { BookOpenText, GitCompare, Play, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { CATEGORY_LABEL, DatasetDialog, fmtMetric, METRIC_HELP, NewRunDialog } from "@/components/nexus/eval-bits";
import { EmptyState, ErrorNote, Loading, Notice, PageHeader, Panel, StatusBadge, Tag } from "@/components/nexus/ui";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Progress } from "@/components/ui/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { fmtDate, fmtMs, timeAgo } from "@/lib/format";
import { useSession, wsKey } from "@/lib/session";

const COLS = ["hit@5", "mrr@10", "ndcg@5", "recall@5"];

export default function EvaluationPage() {
  const { can } = useSession();
  const params = useSearchParams();
  const router = useRouter();
  const [runOpen, setRunOpen] = useState(!!params.get("run_pipeline"));
  const [dsOpen, setDsOpen] = useState(false);
  const [sel, setSel] = useState<string[]>([]);
  const runs = useQuery({ queryKey: wsKey("runs"), queryFn: () => api("/evaluations/runs"),
    refetchInterval: (q) => (q.state.data?.data?.some((r: any) => ["queued", "running"].includes(r.status)) ? 2500 : false) });
  const datasets = useQuery({ queryKey: wsKey("datasets"), queryFn: () => api("/evaluations/datasets") });
  const selRuns = (runs.data?.data ?? []).filter((r: any) => sel.includes(r.id));
  const sameDataset = selRuns.length === 2 && selRuns[0].dataset_id === selRuns[1].dataset_id;

  return (
    <div className="space-y-6">
      <PageHeader title="Evaluation"
        description="Measure retrieval quality against labelled questions. Retrieval metrics are computed from human labels; anything scored by a model is reported separately and marked as model-judged."
        actions={can("member") && (
          <>
            <Button variant="outline" size="sm" onClick={() => setDsOpen(true)}><Plus /> New dataset</Button>
            <Button size="sm" onClick={() => setRunOpen(true)} data-testid="new-run"><Play /> Run evaluation</Button>
          </>
        )} />
      <Tabs defaultValue="runs">
        <TabsList>
          <TabsTrigger value="runs">Runs</TabsTrigger>
          <TabsTrigger value="datasets">Datasets</TabsTrigger>
          <TabsTrigger value="method">Methodology</TabsTrigger>
        </TabsList>
        <TabsContent value="runs" className="mt-4">
          <Panel bodyClassName="p-0" title="Run history" subtitle="Select two runs on the same dataset to compare them side by side"
            actions={<Button size="sm" variant="outline" disabled={!sameDataset} onClick={() => router.push(`/evaluation/compare?a=${sel[0]}&b=${sel[1]}`)} data-testid="compare-btn">
              <GitCompare /> Compare{sel.length ? ` (${sel.length}/2)` : ""}</Button>}>
            {selRuns.length === 2 && !sameDataset && <Notice className="m-3">These runs use different datasets and cannot be compared.</Notice>}
            {runs.isPending ? <Loading className="px-4" /> : runs.error ? <ErrorNote error={runs.error} className="m-4" /> : runs.data.data.length === 0 ? (
              <EmptyState className="m-4" icon={BookOpenText} title="No evaluation runs yet" description="Run your first evaluation to get baseline metrics." />
            ) : (
              <div className="scroll-thin overflow-x-auto">
                <table className="w-full min-w-[980px] text-[13px]">
                  <thead><tr className="border-b border-line text-left text-[11.5px] text-ink-3">
                    <th className="w-10 py-2 pl-4" />
                    <th className="py-2 pr-3 font-medium">Pipeline</th><th className="px-3 py-2 font-medium">Dataset</th><th className="px-3 py-2 font-medium">Run as</th>
                    <th className="px-3 py-2 font-medium">Status</th>
                    {COLS.map((c) => <th key={c} className="px-3 py-2 text-right font-medium" title={METRIC_HELP[c]}>{c}</th>)}
                    <th className="px-3 py-2 text-right font-medium" title={METRIC_HELP.pass_rate}>pass</th>
                    <th className="px-3 py-2 text-right font-medium">p95</th><th className="py-2 pr-4 pl-3 text-right font-medium">When</th>
                  </tr></thead>
                  <tbody>
                    {runs.data.data.map((r: any) => {
                      const m = r.metrics?.retrieval ?? {};
                      return (
                        <tr key={r.id} className="border-b border-line last:border-0 hover:bg-white/[0.02]">
                          <td className="py-2 pl-4">
                            <Checkbox checked={sel.includes(r.id)} aria-label="Select run for comparison" disabled={r.status !== "completed"}
                              onCheckedChange={(v) => setSel((s) => v ? [...s.filter((x) => x !== r.id), r.id].slice(-2) : s.filter((x) => x !== r.id))} />
                          </td>
                          <td className="py-2 pr-3">
                            <Link href={`/evaluation/runs/${r.id}`} className="font-medium text-ink hover:text-teal">{r.pipeline_name}</Link>
                            <div className="flex items-center gap-1 text-[11px] text-ink-3">v{r.pipeline_version}{r.arm_label && <Tag className="ml-1">arm {r.arm_label}</Tag>}</div>
                          </td>
                          <td className="max-w-[200px] truncate px-3 py-2 text-ink-2">{r.dataset_name}</td>
                          <td className="px-3 py-2"><Tag tone={r.run_as_role === "owner" || r.run_as_role === "admin" ? "neutral" : "blue"}>{r.run_as_role}</Tag></td>
                          <td className="px-3 py-2">
                            {["queued", "running"].includes(r.status) ? (
                              <div className="w-28"><Progress value={(r.completed_cases / Math.max(1, r.case_count)) * 100} /><div className="mt-0.5 text-[10.5px] text-ink-3">{r.completed_cases}/{r.case_count}</div></div>
                            ) : <StatusBadge status={r.status} />}
                          </td>
                          {COLS.map((c) => <td key={c} className="px-3 py-2 text-right font-mono tabular text-ink">{fmtMetric(c, m[c])}</td>)}
                          <td className="px-3 py-2 text-right font-mono tabular text-ink">{fmtMetric("pass_rate", r.metrics?.pass_rate)}</td>
                          <td className="px-3 py-2 text-right font-mono tabular text-ink-2">{fmtMs(r.metrics?.operational?.latency_p95_ms)}</td>
                          <td className="py-2 pr-4 pl-3 text-right text-[12px] text-ink-2" title={fmtDate(r.created_at)}>{timeAgo(r.created_at)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </TabsContent>
        <TabsContent value="datasets" className="mt-4">
          {datasets.isPending ? <Loading /> : datasets.data?.data?.length === 0 ? (
            <EmptyState icon={BookOpenText} title="No datasets" description="Create a dataset of questions with labelled relevant documents." />
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {datasets.data?.data?.map((d: any) => (
                <Link key={d.id} href={`/evaluation/datasets/${d.id}`} className="group rounded-lg border border-line bg-panel p-4 hover:border-line-strong">
                  <div className="flex items-center gap-2">
                    <span className="font-heading text-[14px] font-semibold text-ink group-hover:text-teal">{d.name}</span>
                    {d.is_demo && <Tag tone="amber">DEMO DATA</Tag>}
                  </div>
                  <p className="mt-1 line-clamp-2 text-[12.5px] text-ink-2">{d.description}</p>
                  <div className="mt-3 flex flex-wrap gap-1">
                    {Object.entries(d.categories).map(([k, v]) => <Tag key={k}>{CATEGORY_LABEL[k] ?? k} {v as number}</Tag>)}
                  </div>
                  <div className="mt-3 border-t border-line pt-2 text-[11.5px] text-ink-3">{d.case_count} cases · {d.run_count} runs · created {timeAgo(d.created_at)}</div>
                </Link>
              ))}
            </div>
          )}
        </TabsContent>
        <TabsContent value="method" className="mt-4">
          <Panel title="How NEXUS evaluates retrieval">
            <div className="grid gap-6 text-[13px] leading-relaxed text-ink-2 lg:grid-cols-2">
              <div className="space-y-3">
                <p><strong className="text-ink">Labels, not vibes.</strong> Each case lists the documents that answer it, graded 3 (authoritative), 2 (supporting) or 1 (related), plus verbatim evidence sentences. Ranking metrics are computed over the de-duplicated document ranking produced by the real pipeline.</p>
                <p><strong className="text-ink">Ranking metrics.</strong> Hit@k, Recall@k, Precision@k, MRR@10 and graded nDCG@k. Evidence-hit@k checks that a top-k chunk actually contains a labelled evidence sentence, so a right document with the wrong chunk does not count.</p>
                <p><strong className="text-ink">Answer behaviour.</strong> No-evidence cases expect abstention. Permission cases expect an answer only when the run&apos;s role can see the source. Pass = relevant document in the top 5, no false abstention, and citations pointing to labelled sources.</p>
              </div>
              <div className="space-y-3">
                <p><strong className="text-ink">Model-judged metrics</strong> (faithfulness, answer relevance) are optional, need a configured judge model, and are always shown separately with the judge named. They are never mixed into label-based metrics.</p>
                <p><strong className="text-ink">Operational metrics.</strong> Average, p50 and p95 latency are measured per request; token counts and costs come from provider usage and a fixed price table.</p>
                <p><strong className="text-ink">Reproducibility.</strong> Every run stores the exact pipeline version, configuration snapshot and index it used. Thresholds in the demo pipelines were set on this small dataset, so treat its numbers as indicative, not as a benchmark.</p>
              </div>
            </div>
          </Panel>
        </TabsContent>
      </Tabs>
      <NewRunDialog open={runOpen} onOpenChange={setRunOpen} pipelineId={params.get("run_pipeline") ?? undefined} />
      <DatasetDialog open={dsOpen} onOpenChange={setDsOpen} />
    </div>
  );
}
