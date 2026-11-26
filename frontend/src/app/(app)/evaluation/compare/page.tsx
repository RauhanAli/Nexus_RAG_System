"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { BarChartCard } from "@/components/nexus/charts";
import { CATEGORY_LABEL, Delta, fmtMetric, METRIC_HELP } from "@/components/nexus/eval-bits";
import { configDiff } from "@/components/nexus/pipeline-bits";
import { ErrorNote, Loading, NativeSelect, PageHeader, Panel, Tag } from "@/components/nexus/ui";
import { api } from "@/lib/api";
import { fmtMs } from "@/lib/format";
import { wsKey } from "@/lib/session";
import { cn } from "@/lib/utils";

const ROWS: { key: string; label: string; get: (m: any) => number | null; invert?: boolean; pct?: boolean; ms?: boolean }[] = [
  { key: "hit@1", label: "Hit@1", get: (m) => m.retrieval?.["hit@1"] },
  { key: "hit@5", label: "Hit@5", get: (m) => m.retrieval?.["hit@5"] },
  { key: "mrr@10", label: "MRR@10", get: (m) => m.retrieval?.["mrr@10"] },
  { key: "ndcg@5", label: "nDCG@5", get: (m) => m.retrieval?.["ndcg@5"] },
  { key: "recall@5", label: "Recall@5", get: (m) => m.retrieval?.["recall@5"] },
  { key: "precision@5", label: "Precision@5", get: (m) => m.retrieval?.["precision@5"] },
  { key: "evidence_hit@5", label: "Evidence hit@5", get: (m) => m.retrieval?.["evidence_hit@5"] },
  { key: "pass_rate", label: "Pass rate", get: (m) => m.pass_rate, pct: true },
  { key: "citation_precision", label: "Citation precision", get: (m) => m.retrieval?.citation_precision },
  { key: "false_abstention", label: "False abstention", get: (m) => m.abstention?.false_abstention_rate, invert: true, pct: true },
  { key: "abstention", label: "Abstention accuracy", get: (m) => m.abstention?.accuracy, pct: true },
  { key: "p95", label: "Latency p95", get: (m) => m.operational?.latency_p95_ms, invert: true, ms: true },
  { key: "avg", label: "Latency avg", get: (m) => m.operational?.latency_avg_ms, invert: true, ms: true },
];

function RunHead({ r, tag }: { r: any; tag: string }) {
  return (
    <div className="min-w-0">
      <div className="flex items-center gap-2"><Tag tone={tag === "A" ? "neutral" : "teal"}>{tag}</Tag>
        <Link href={`/evaluation/runs/${r.id}`} className="truncate font-medium text-ink hover:text-teal">{r.pipeline_name}</Link></div>
      <div className="mt-0.5 text-[11.5px] text-ink-3">v{r.pipeline_version} · as {r.run_as_role}{r.arm_label ? ` · arm ${r.arm_label}` : ""} · {r.index?.name}</div>
    </div>
  );
}

export default function ComparePage() {
  const params = useSearchParams();
  const a = params.get("a"), b = params.get("b");
  const [only, setOnly] = useState("changed");
  const cmp = useQuery({ queryKey: wsKey("compare", a, b), queryFn: () => api(`/evaluations/compare?a=${a}&b=${b}`), enabled: !!a && !!b });
  if (!a || !b) return <ErrorNote error="Choose two runs from the Evaluation page to compare." />;
  if (cmp.isPending) return <Loading />;
  if (cmp.error) return <ErrorNote error={cmp.error} />;
  const { a: A, b: B, cases, summary } = cmp.data;
  const diff = configDiff(A.config, B.config);
  const idxChanged = A.index?.id !== B.index?.id;
  const shown = cases.filter((c: any) => only === "all" || (only === "changed" ? c.change !== "same" : c.change === only));
  const cats = Object.keys(A.metrics.by_category);

  return (
    <div className="space-y-6">
      <PageHeader eyebrow={`Comparison · ${A.dataset_name}`} title="Compare runs" description="B is measured against A. Green means B is better for that metric (lower is better for latency and false abstention)." />
      <div className="grid gap-3 md:grid-cols-[1fr_auto_1fr] md:items-center">
        <Panel><RunHead r={A} tag="A" /></Panel>
        <ArrowRight className="mx-auto hidden size-4 text-ink-3 md:block" />
        <Panel><RunHead r={B} tag="B" /></Panel>
      </div>
      <Panel title="What changed" subtitle="Configuration differences between the two runs">
        {diff.length === 0 && !idxChanged ? <p className="text-[13px] text-ink-2">Identical configuration — differences come from data or index changes between runs, or run-as role ({A.run_as_role} vs {B.run_as_role}).</p> : (
          <div className="flex flex-wrap gap-1.5">
            {idxChanged && <Tag tone="amber">index: {A.index?.name} → {B.index?.name}</Tag>}
            {diff.map((d) => <Tag key={d.key} tone="amber">{d.key}: {String(d.from)} → {String(d.to)}</Tag>)}
            {A.run_as_role !== B.run_as_role && <Tag tone="blue">run as: {A.run_as_role} → {B.run_as_role}</Tag>}
          </div>
        )}
      </Panel>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <Panel title="Metrics" bodyClassName="p-0">
          <table className="w-full text-[13px]">
            <thead><tr className="border-b border-line text-left text-[11.5px] text-ink-3">
              <th className="py-2 pl-4 font-medium">Metric</th><th className="px-3 py-2 text-right font-medium">A</th><th className="px-3 py-2 text-right font-medium">B</th><th className="py-2 pr-4 pl-3 text-right font-medium">Δ (B − A)</th>
            </tr></thead>
            <tbody>
              {ROWS.map((row) => {
                const va = row.get(A.metrics), vb = row.get(B.metrics);
                return (
                  <tr key={row.key} className="border-b border-line last:border-0">
                    <td className="py-1.5 pl-4 text-ink-2" title={METRIC_HELP[row.key]}>{row.label}</td>
                    <td className="px-3 py-1.5 text-right font-mono tabular text-ink">{row.ms ? fmtMs(va) : fmtMetric(row.pct ? "rate" : "x", va)}</td>
                    <td className="px-3 py-1.5 text-right font-mono tabular text-ink">{row.ms ? fmtMs(vb) : fmtMetric(row.pct ? "rate" : "x", vb)}</td>
                    <td className="py-1.5 pr-4 pl-3 text-right">{row.ms ? <Delta a={va} b={vb} invert ms /> : <Delta a={va} b={vb} invert={row.invert} pct={row.pct} />}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Panel>
        <BarChartCard title="Pass rate by category" subtitle="A vs B" data={cats.map((k) => ({ cat: CATEGORY_LABEL[k] ?? k, A: A.metrics.by_category[k]?.pass_rate, B: B.metrics.by_category[k]?.pass_rate }))}
          xKey="cat" xLabel="Category" series={[{ key: "A", label: "A" }, { key: "B", label: "B" }]} horizontal height={cats.length * 44 + 30}
          fmt={(v) => (v == null ? "—" : `${Math.round(v * 100)}%`)} yDomain={[0, 1]} />
      </div>
      <Panel title="Per-case changes" subtitle={`${summary.improved} improved · ${summary.regressed} regressed · ${summary.same} unchanged (pass/fail)`} bodyClassName="p-0"
        actions={<NativeSelect value={only} onChange={(e) => setOnly(e.target.value)} aria-label="Show cases">
          <option value="changed">Changed ({summary.improved + summary.regressed})</option><option value="regressed">Regressed</option><option value="improved">Improved</option><option value="all">All</option>
        </NativeSelect>}>
        <div className="scroll-thin overflow-x-auto">
          <table className="w-full min-w-[760px] text-[13px]">
            <thead><tr className="border-b border-line text-left text-[11.5px] text-ink-3">
              <th className="py-2 pl-4 font-medium">Question</th><th className="px-3 py-2 font-medium">Category</th><th className="px-3 py-2 font-medium">Change</th>
              <th className="px-3 py-2 text-right font-medium">Rank A → B</th><th className="py-2 pr-4 pl-3 font-medium">Failure (B)</th>
            </tr></thead>
            <tbody>
              {shown.map((c: any) => (
                <tr key={c.case_id} className="border-b border-line last:border-0">
                  <td className="max-w-[420px] py-2 pl-4 text-ink">{c.question}</td>
                  <td className="px-3 py-2"><Tag>{CATEGORY_LABEL[c.category] ?? c.category}</Tag></td>
                  <td className="px-3 py-2"><span className={cn("text-[12px] font-medium", c.change === "improved" ? "text-teal" : c.change === "regressed" ? "text-danger" : "text-ink-3")}>{c.change}</span></td>
                  <td className="px-3 py-2 text-right font-mono tabular text-ink-2">{c.a.first_relevant_rank ?? "—"} → {c.b.first_relevant_rank ?? "—"}</td>
                  <td className="py-2 pr-4 pl-3 text-[12px] text-ink-2">{c.b.failure_reason ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {shown.length === 0 && <p className="p-4 text-[13px] text-ink-2">No cases in this view.</p>}
        </div>
      </Panel>
    </div>
  );
}
