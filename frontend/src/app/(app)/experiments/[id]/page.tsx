"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trophy } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { BarChartCard } from "@/components/nexus/charts";
import { CATEGORY_LABEL, fmtMetric, METRIC_HELP } from "@/components/nexus/eval-bits";
import { StageChips } from "@/components/nexus/pipeline-bits";
import { ErrorNote, Loading, Notice, PageHeader, Panel, StatusBadge, Tag } from "@/components/nexus/ui";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { fmtMs, fmtPct } from "@/lib/format";
import { useSession, wsKey } from "@/lib/session";
import { cn } from "@/lib/utils";

const METRICS: { key: string; label: string; get: (m: any) => number | null; lowerBetter?: boolean; ms?: boolean; pct?: boolean }[] = [
  { key: "hit@1", label: "Hit@1", get: (m) => m.retrieval["hit@1"] },
  { key: "hit@5", label: "Hit@5", get: (m) => m.retrieval["hit@5"] },
  { key: "mrr@10", label: "MRR@10", get: (m) => m.retrieval["mrr@10"] },
  { key: "ndcg@5", label: "nDCG@5", get: (m) => m.retrieval["ndcg@5"] },
  { key: "recall@5", label: "Recall@5", get: (m) => m.retrieval["recall@5"] },
  { key: "evidence_hit@1", label: "Evidence hit@1", get: (m) => m.retrieval["evidence_hit@1"] },
  { key: "pass_rate", label: "Pass rate", get: (m) => m.pass_rate, pct: true },
  { key: "citation_precision", label: "Citation precision", get: (m) => m.retrieval.citation_precision },
  { key: "false_abstention", label: "False abstention", get: (m) => m.abstention?.false_abstention_rate, lowerBetter: true, pct: true },
  { key: "p95", label: "Latency p95", get: (m) => m.operational?.latency_p95_ms, lowerBetter: true, ms: true },
];

function findings(runs: any[]): string[] {
  const done = runs.filter((r) => r.metrics);
  if (done.length < 2) return [];
  const base = done[0];
  const out: string[] = [];
  const by = (k: string) => [...done].sort((a, b) => b.metrics.retrieval[k] - a.metrics.retrieval[k]);
  const mrr = by("mrr@10");
  out.push(`Highest MRR@10: arm ${mrr[0].arm_label} (${mrr[0].pipeline_name}) at ${mrr[0].metrics.retrieval["mrr@10"].toFixed(3)}, vs ${base.metrics.retrieval["mrr@10"].toFixed(3)} for baseline arm ${base.arm_label}.`);
  const h1 = by("hit@1");
  out.push(`Top-1 accuracy ranges from ${(h1[h1.length - 1].metrics.retrieval["hit@1"] * 100).toFixed(0)}% (arm ${h1[h1.length - 1].arm_label}) to ${(h1[0].metrics.retrieval["hit@1"] * 100).toFixed(0)}% (arm ${h1[0].arm_label}).`);
  const lat = [...done].sort((a, b) => a.metrics.operational.latency_p95_ms - b.metrics.operational.latency_p95_ms);
  out.push(`Fastest p95: arm ${lat[0].arm_label} (${fmtMs(lat[0].metrics.operational.latency_p95_ms)}); slowest: arm ${lat[lat.length - 1].arm_label} (${fmtMs(lat[lat.length - 1].metrics.operational.latency_p95_ms)}).`);
  const pr = [...done].sort((a, b) => b.metrics.pass_rate - a.metrics.pass_rate);
  out.push(`End-to-end pass rate peaks at ${fmtPct(pr[0].metrics.pass_rate)} (arm ${pr[0].arm_label}).`);
  const top = pr[0].metrics;
  if (top.retrieval["hit@5"] >= 0.95 && top.pass_rate < 0.9) {
    out.push(`Arm ${pr[0].arm_label} finds a relevant document in the top 5 for ${fmtPct(top.retrieval["hit@5"])} of answerable cases, so most of its failures come after retrieval (answer generation or abstention).`);
  }
  return out;
}

export default function ExperimentPage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const { can } = useSession();
  const exp = useQuery({ queryKey: wsKey("experiment", id), queryFn: () => api(`/experiments/${id}`),
    refetchInterval: (q) => (q.state.data?.status === "running" ? 2500 : false) });
  const [conclusion, setConclusion] = useState("");
  useEffect(() => { if (exp.data) setConclusion(exp.data.conclusion ?? ""); }, [exp.data?.conclusion]);
  const save = useMutation({ mutationFn: () => api(`/experiments/${id}`, { method: "PATCH", body: { conclusion } }),
    onSuccess: () => { toast.success("Conclusion saved"); qc.invalidateQueries({ queryKey: wsKey("experiment", id) }); } });

  if (exp.isPending) return <Loading />;
  if (exp.error) return <ErrorNote error={exp.error} />;
  const e = exp.data;
  const runs = e.runs ?? [];
  const done = runs.filter((r: any) => r.metrics);
  const series = done.slice(0, 5).map((r: any) => ({ key: r.arm_label, label: `${r.arm_label} · ${r.pipeline_name}` }));
  const best = (metric: (typeof METRICS)[number]) => {
    const vals = done.map((r: any) => metric.get(r.metrics)).filter((v: any) => v != null);
    return metric.lowerBetter ? Math.min(...vals) : Math.max(...vals);
  };
  const cats = done[0] ? Object.keys(done[0].metrics.by_category) : [];

  return (
    <div className="space-y-6">
      <PageHeader eyebrow={`Experiment · ${e.dataset_name}`} title={e.name} description={e.hypothesis} actions={<StatusBadge status={e.status} />} />
      {e.status === "running" && (
        <Panel><div className="flex items-center gap-4"><Progress className="flex-1" value={(e.progress.completed / Math.max(1, e.progress.total)) * 100} />
          <span className="font-mono text-[12px] text-ink-2">{e.progress.completed}/{e.progress.total} case runs</span></div></Panel>
      )}

      <Panel title="Arms" bodyClassName="p-0">
        <ul className="divide-y divide-line">
          {runs.map((r: any) => (
            <li key={r.id} className="flex flex-wrap items-center gap-3 px-4 py-2.5">
              <Tag tone="teal">{r.arm_label}</Tag>
              <Link href={`/evaluation/runs/${r.id}`} className="min-w-[180px] font-medium text-ink hover:text-teal">{r.pipeline_name} <span className="font-mono text-[11px] text-ink-3">v{r.pipeline_version}</span></Link>
              <div className="min-w-0 flex-1"><StageChips cfg={r.config} /></div>
              <span className="font-mono text-[11px] text-ink-3">{r.index?.name}</span>
              <StatusBadge status={r.status} />
            </li>
          ))}
        </ul>
      </Panel>

      {done.length >= 2 && (
        <>
          <Panel title="Results" subtitle="Label-based metrics on identical questions. Best value per metric is highlighted." bodyClassName="p-0">
            <div className="scroll-thin overflow-x-auto">
              <table className="w-full min-w-[720px] text-[13px]">
                <thead><tr className="border-b border-line text-left text-[11.5px] text-ink-3">
                  <th className="py-2 pl-4 font-medium">Metric</th>
                  {done.map((r: any) => <th key={r.id} className="px-3 py-2 text-right font-medium">Arm {r.arm_label}</th>)}
                </tr></thead>
                <tbody>
                  {METRICS.map((m) => {
                    const b = best(m);
                    return (
                      <tr key={m.key} className="border-b border-line last:border-0">
                        <td className="py-1.5 pl-4 text-ink-2" title={METRIC_HELP[m.key]}>{m.label}</td>
                        {done.map((r: any) => {
                          const v = m.get(r.metrics);
                          const isBest = v != null && v === b;
                          return (
                            <td key={r.id} className={cn("px-3 py-1.5 text-right font-mono tabular", isBest ? "font-semibold text-teal" : "text-ink")}>
                              {isBest && <Trophy className="mr-1 inline size-3" aria-label="best" />}
                              {m.ms ? fmtMs(v) : m.pct ? fmtPct(v) : fmtMetric("x", v)}
                            </td>
                          );
                        })}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Panel>

          <div className="grid gap-4 lg:grid-cols-2">
            <BarChartCard title="Ranking quality by arm" subtitle="Hit@1 · MRR@10 · nDCG@5"
              data={["hit@1", "mrr@10", "ndcg@5"].map((k) => Object.fromEntries([["metric", k], ...done.slice(0, 5).map((r: any) => [r.arm_label, r.metrics.retrieval[k]])]))}
              xKey="metric" xLabel="Metric" series={series} yDomain={[0, 1]} fmt={(v) => (v == null ? "—" : Number(v).toFixed(2))} />
            <BarChartCard title="Latency p95 by arm" subtitle="Per-case end-to-end latency, including reranking and answer composition"
              data={done.map((r: any) => ({ arm: `Arm ${r.arm_label}`, p95: Math.round(r.metrics.operational.latency_p95_ms) }))}
              xKey="arm" xLabel="Arm" series={[{ key: "p95", label: "p95 latency (ms)" }]} horizontal height={done.length * 40 + 30} fmt={(v) => `${v} ms`} />
          </div>
          <BarChartCard title="Pass rate by category and arm" subtitle="Where each pipeline wins or loses"
            data={cats.map((k) => Object.fromEntries([["cat", CATEGORY_LABEL[k] ?? k], ...done.slice(0, 5).map((r: any) => [r.arm_label, r.metrics.by_category[k]?.pass_rate])]))}
            xKey="cat" xLabel="Category" series={series} yDomain={[0, 1]} height={260} fmt={(v) => (v == null ? "—" : `${Math.round(v * 100)}%`)} />

          <div className="grid gap-4 lg:grid-cols-2">
            <Panel title="Computed findings" subtitle="Generated from the numbers above, not written by a model">
              <ul className="list-disc space-y-1.5 pl-4 text-[13px] leading-relaxed text-ink-2">{findings(done).map((f) => <li key={f}>{f}</li>)}</ul>
              {runs.length > 5 && <Notice className="mt-3">Charts show the first five arms; the table includes all.</Notice>}
            </Panel>
            <Panel title="Conclusion" subtitle="Your interpretation, saved with the experiment">
              <Textarea rows={6} value={conclusion} onChange={(ev) => setConclusion(ev.target.value)} disabled={!can("member")}
                placeholder="What did you learn, and which pipeline should become the default?" />
              {can("member") && <Button size="sm" className="mt-2" onClick={() => save.mutate()} disabled={save.isPending || conclusion === (e.conclusion ?? "")}>Save conclusion</Button>}
            </Panel>
          </div>
        </>
      )}
    </div>
  );
}
