"use client";

import { useQuery } from "@tanstack/react-query";
import { Check, ChevronDown, ChevronRight, GitCompare, Lock, Play, X } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Fragment, useMemo, useState } from "react";
import { BarChartCard } from "@/components/nexus/charts";
import { CATEGORY_LABEL, fmtMetric, METRIC_HELP, NewRunDialog } from "@/components/nexus/eval-bits";
import { ErrorNote, KV, LinkButton, Loading, Mono, NativeSelect, Notice, PageHeader, Panel, ScoreBar, Stat, StatusBadge, Tag } from "@/components/nexus/ui";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { api } from "@/lib/api";
import { fmtDate, fmtMs, fmtNum, fmtPct } from "@/lib/format";
import { useSession, wsKey } from "@/lib/session";
import { cn } from "@/lib/utils";

function CaseRow({ r }: { r: any }) {
  const [open, setOpen] = useState(false);
  const c = r.case;
  const relevant = new Set(c.relevant_documents.map((d: any) => d.document_id));
  const m = r.metrics ?? {};
  return (
    <Fragment>
      <tr className={cn("cursor-pointer border-b border-line hover:bg-white/[0.02]", open && "bg-white/[0.02]")} onClick={() => setOpen(!open)}>
        <td className="py-2 pl-3">{open ? <ChevronDown className="size-3.5 text-ink-3" /> : <ChevronRight className="size-3.5 text-ink-3" />}</td>
        <td className="py-2 pr-3">
          <div className="line-clamp-2 text-ink">{c.question}</div>
          {r.failure_reason && <div className="mt-0.5 text-[11.5px] text-amber">{r.failure_reason}</div>}
        </td>
        <td className="px-3 py-2"><Tag>{CATEGORY_LABEL[c.category] ?? c.category}</Tag></td>
        <td className="px-3 py-2">{r.passed ? <span className="inline-flex items-center gap-1 text-[12px] text-teal"><Check className="size-3.5" /> pass</span>
          : <span className="inline-flex items-center gap-1 text-[12px] text-danger"><X className="size-3.5" /> fail</span>}</td>
        <td className="px-3 py-2 text-right font-mono tabular text-ink">{m.first_relevant_rank ?? "—"}</td>
        <td className="px-3 py-2 text-right font-mono tabular text-ink">{fmtMetric("mrr", m["mrr@10"])}</td>
        <td className="px-3 py-2 text-right font-mono tabular text-ink">{fmtMetric("ndcg", m["ndcg@5"])}</td>
        <td className="px-3 py-2 text-[12px]">{r.abstained ? <Tag tone="amber">abstained</Tag> : <Tag>answered</Tag>}</td>
        <td className="py-2 pr-3 pl-3 text-right font-mono text-[12px] text-ink-2">{fmtMs(r.latency_ms)}</td>
      </tr>
      {open && (
        <tr className="border-b border-line bg-shell-2/50">
          <td />
          <td colSpan={8} className="py-3 pr-4">
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="space-y-3 text-[13px]">
                <div>
                  <div className="eyebrow mb-1">Expected</div>
                  <p className={cn("text-ink-2", c.redacted && "italic text-ink-3")}>{c.expected_behavior === "abstain" ? "Abstain — the corpus does not answer this." : c.reference_answer || "—"}</p>
                  {c.access_role && <p className="mt-1 text-[11.5px] text-ink-3">Answerable only for role <Tag tone="blue">{c.access_role}</Tag> or higher; this run used <Tag>{r.run_as_role ?? "—"}</Tag>.</p>}
                </div>
                <div>
                  <div className="eyebrow mb-1">Generated answer</div>
                  <p className={cn("whitespace-pre-wrap text-ink", r.redacted && "italic text-ink-3")}>{r.answer ?? "Answer generation was off."}</p>
                </div>
                {r.judge && (
                  <div className="rounded-md border border-[#8c7fe8]/30 bg-[#8c7fe8]/[0.06] p-2.5">
                    <div className="eyebrow mb-1 text-[#b4abf2]">Model-judged · {r.judge.judge}</div>
                    <p className="text-[12.5px] text-ink-2">faithfulness {fmtMetric("x", r.judge.faithfulness)} · relevance {fmtMetric("x", r.judge.answer_relevance)} · context precision {fmtMetric("x", r.judge.context_precision)}{r.judge.rationale && ` — ${r.judge.rationale}`}</p>
                  </div>
                )}
                {r.request_id && <Link href={`/search?id=${r.request_id}`} className="inline-block text-[12px] text-teal hover:underline">Open full retrieval trace →</Link>}
              </div>
              <div>
                <div className="eyebrow mb-1">Ranked documents <span className="normal-case tracking-normal text-ink-3">(✓ = labelled relevant)</span></div>
                <ol className="space-y-1 text-[12.5px]">
                  {r.ranked_documents.map((d: any, i: number) => (
                    <li key={d.document_id} className="flex items-center gap-2">
                      <span className="w-5 text-right font-mono text-[11px] text-ink-3">{i + 1}</span>
                      {relevant.has(d.document_id) ? <Check className="size-3.5 shrink-0 text-teal" /> : <span className="size-3.5 shrink-0" />}
                      {d.restricted ? <span className="flex items-center gap-1 text-ink-3 italic"><Lock className="size-3" /> restricted document</span>
                        : <Link href={`/documents/${d.document_id}`} className="truncate text-ink hover:text-teal">{d.title ?? "deleted document"}</Link>}
                    </li>
                  ))}
                </ol>
                {c.relevant_documents.length > 0 && (
                  <div className="mt-3">
                    <div className="eyebrow mb-1">Labelled relevant</div>
                    <ul className="space-y-0.5 text-[12.5px]">
                      {c.relevant_documents.map((d: any) => (
                        <li key={d.document_id} className="flex items-center gap-2"><Tag tone={d.grade === 3 ? "teal" : "neutral"}>grade {d.grade}</Tag>
                          <span className={d.restricted ? "text-ink-3 italic" : "text-ink-2"}>{d.restricted ? "restricted document" : d.title}</span></li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </div>
          </td>
        </tr>
      )}
    </Fragment>
  );
}

export default function RunPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { can } = useSession();
  const [filter, setFilter] = useState("all");
  const [cat, setCat] = useState("");
  const [rerun, setRerun] = useState(false);
  const run = useQuery({ queryKey: wsKey("run", id), queryFn: () => api(`/evaluations/runs/${id}`),
    refetchInterval: (q) => (["queued", "running"].includes(q.state.data?.status) ? 2000 : false) });
  const others = useQuery({ queryKey: wsKey("runs"), queryFn: () => api("/evaluations/runs") });

  const failures = useMemo(() => {
    const out: Record<string, number> = {};
    for (const r of run.data?.results ?? []) if (!r.passed && r.failure_reason) {
      const k = r.failure_reason.split(/[:(]/)[0].trim();
      out[k] = (out[k] ?? 0) + 1;
    }
    return Object.entries(out).sort((a, b) => b[1] - a[1]);
  }, [run.data]);

  if (run.isPending) return <Loading />;
  if (run.error) return <ErrorNote error={run.error} />;
  const r = run.data;
  const m = r.metrics;
  const ret = m?.retrieval ?? {};
  const results = r.results.filter((x: any) => (filter === "all" || (filter === "failed" ? !x.passed : x.passed)) && (!cat || x.case.category === cat));
  const comparable = (others.data?.data ?? []).filter((o: any) => o.id !== r.id && o.dataset_id === r.dataset_id && o.status === "completed");
  const anyRedacted = r.results.some((x: any) => x.redacted || x.case.redacted);

  return (
    <div className="space-y-6">
      <PageHeader eyebrow={`Evaluation run · ${r.dataset_name}`} title={`${r.pipeline_name} · v${r.pipeline_version}`}
        description={<span className="flex flex-wrap items-center gap-2"><StatusBadge status={r.status} /> run as <Tag tone="blue">{r.run_as_role}</Tag>
          {r.arm_label && <Link href={`/experiments/${r.experiment_id}`}><Tag>experiment arm {r.arm_label}</Tag></Link>}
          <span className="text-ink-3">{fmtDate(r.created_at)}{r.finished_at && r.started_at && ` · took ${fmtMs(new Date(r.finished_at).getTime() - new Date(r.started_at).getTime())}`}</span></span>}
        actions={
          <>
            {comparable.length > 0 && (
              <NativeSelect aria-label="Compare with" value="" onChange={(e) => e.target.value && router.push(`/evaluation/compare?a=${e.target.value}&b=${r.id}`)} className="max-w-[240px]">
                <option value="">Compare with…</option>
                {comparable.map((o: any) => <option key={o.id} value={o.id}>{o.pipeline_name} v{o.pipeline_version} · {o.run_as_role}{o.arm_label ? ` · arm ${o.arm_label}` : ""}</option>)}
              </NativeSelect>
            )}
            <LinkButton size="sm" variant="outline" href={`/pipelines/${r.pipeline_id}`}>Pipeline</LinkButton>
            {can("member") && <Button size="sm" onClick={() => setRerun(true)}><Play /> Run again</Button>}
          </>
        } />
      {["queued", "running"].includes(r.status) && (
        <Panel><div className="flex items-center gap-4"><Progress value={(r.completed_cases / Math.max(1, r.case_count)) * 100} className="flex-1" />
          <span className="font-mono text-[12px] text-ink-2">{r.completed_cases}/{r.case_count} cases</span></div></Panel>
      )}
      {r.status === "failed" && <ErrorNote error={r.error ?? "Run failed"} />}
      {anyRedacted && <Notice>Some cases quote documents your role cannot read. Their answers and labels are hidden; aggregate metrics are still shown.</Notice>}

      {m && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
            {[["Hit@5", ret["hit@5"]], ["MRR@10", ret["mrr@10"]], ["nDCG@5", ret["ndcg@5"]], ["Recall@5", ret["recall@5"]], ["Precision@5", ret["precision@5"]]].map(([k, v]) => (
              <div key={k as string} title={METRIC_HELP[(k as string).toLowerCase()]}><Stat label={k as string} value={fmtMetric("x", v as number)} /></div>
            ))}
            <div title={METRIC_HELP.pass_rate}><Stat label="Pass rate" value={fmtPct(m.pass_rate)} tone="teal" hint={`${Math.round(m.pass_rate * m.cases)}/${m.cases} cases`} /></div>
            <Stat label="Abstention accuracy" value={fmtPct(m.abstention?.accuracy)} hint={`${m.abstain_cases} no-answer cases`} />
            <Stat label="Latency p95" value={fmtMs(m.operational?.latency_p95_ms)} hint={`avg ${fmtMs(m.operational?.latency_avg_ms)}`} />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <BarChartCard title="Ranking quality by cutoff" subtitle={`Computed from labels · ${m.answerable_cases} answerable cases`}
              data={[1, 3, 5, 10].map((k) => ({ k: `@${k}`, hit: ret[`hit@${k}`], recall: ret[`recall@${k}`], ndcg: ret[`ndcg@${k}`] }))}
              xKey="k" xLabel="Cutoff" series={[{ key: "hit", label: "Hit" }, { key: "recall", label: "Recall" }, { key: "ndcg", label: "nDCG" }]}
              fmt={(v) => (v == null ? "—" : Number(v).toFixed(2))} yDomain={[0, 1]} />
            <Panel title="By category" subtitle="Pass rate and Hit@5 per question type">
              <table className="w-full text-[12.5px]">
                <thead><tr className="text-left text-[11px] text-ink-3"><th className="pb-2 font-medium">Category</th><th className="pb-2 text-right font-medium">Cases</th>
                  <th className="pb-2 pl-4 font-medium">Pass rate</th><th className="pb-2 pl-4 font-medium">Hit@5</th></tr></thead>
                <tbody>
                  {Object.entries(m.by_category).map(([k, v]: [string, any]) => (
                    <tr key={k} className="border-t border-line">
                      <td className="py-1.5"><button className="text-ink hover:text-teal" onClick={() => setCat(cat === k ? "" : k)}>{CATEGORY_LABEL[k] ?? k}</button></td>
                      <td className="py-1.5 text-right font-mono text-ink-2">{v.cases}</td>
                      <td className="py-1.5 pl-4"><ScoreBar value={v.pass_rate} warnBelow={0.7} /></td>
                      <td className="py-1.5 pl-4">{v["hit@5"] == null ? <span className="text-[11.5px] text-ink-3">n/a (abstain)</span> : <ScoreBar value={v["hit@5"]} warnBelow={0.8} />}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Panel>
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            <Panel title="Answers & citations" subtitle="Label-based">
              <KV items={[
                ["Citation precision", <span key="a" title={METRIC_HELP.citation_precision} className="font-mono">{fmtMetric("x", ret.citation_precision)}</span>],
                ["Citation support", <span key="b" title={METRIC_HELP.citation_support} className="font-mono">{fmtMetric("x", ret.citation_support)}</span>],
                ["Invalid citations", <span key="c" className="font-mono">{fmtMetric("x", ret.invalid_citations)}</span>],
                ["False abstention", <span key="d" title={METRIC_HELP.false_abstention} className="font-mono">{fmtPct(m.abstention?.false_abstention_rate)}</span>],
                ["Answer token F1", <span key="e" title={METRIC_HELP.answer_f1} className="font-mono">{fmtMetric("x", ret.answer_f1)}</span>],
                ["Evidence hit@5", <span key="f" title={METRIC_HELP["evidence_hit@5"]} className="font-mono">{fmtMetric("x", ret["evidence_hit@5"])}</span>],
              ]} />
            </Panel>
            <Panel title={<span className="flex items-center gap-2">Model-judged <Tag tone="neutral">not label-based</Tag></span>} subtitle={r.judge_model ?? "No judge model"}>
              {m.model_judged ? (
                <KV items={Object.entries(m.model_judged).filter(([k]) => k !== "judge").map(([k, v]) => [k.replace(/_/g, " "), <span key={k} className="font-mono">{typeof v === "number" ? fmtMetric("x", v) : String(v)}</span>])} />
              ) : <p className="text-[13px] text-ink-2">No model judge was configured for this run, so faithfulness and answer relevance were not scored. Nothing is estimated in their place.</p>}
            </Panel>
            <Panel title="Operational" subtitle="Measured per case">
              <KV items={[["Latency avg", fmtMs(m.operational?.latency_avg_ms)], ["Latency p50", fmtMs(m.operational?.latency_p50_ms)], ["Latency p95", fmtMs(m.operational?.latency_p95_ms)],
                ["Tokens", fmtNum(m.operational?.tokens_total)], ["Cost", `$${(m.operational?.cost_usd_total ?? 0).toFixed(4)}`]]} />
            </Panel>
          </div>

          {failures.length > 0 && (
            <Panel title="Failure analysis" subtitle="Why cases failed, grouped">
              <div className="flex flex-wrap gap-2">
                {failures.map(([k, n]) => <button key={k} onClick={() => setFilter("failed")} className="rounded-md border border-line px-2.5 py-1 text-[12.5px] text-ink-2 hover:border-line-strong"><span className="font-mono text-danger">{n}</span> {k}</button>)}
              </div>
            </Panel>
          )}
        </>
      )}

      <Panel title="Cases" bodyClassName="p-0" actions={
        <div className="flex gap-2">
          <NativeSelect aria-label="Result filter" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="all">All ({r.results.length})</option>
            <option value="failed">Failed ({r.results.filter((x: any) => !x.passed).length})</option>
            <option value="passed">Passed ({r.results.filter((x: any) => x.passed).length})</option>
          </NativeSelect>
          <NativeSelect aria-label="Category" value={cat} onChange={(e) => setCat(e.target.value)}>
            <option value="">All categories</option>
            {Object.keys(CATEGORY_LABEL).map((k) => <option key={k} value={k}>{CATEGORY_LABEL[k]}</option>)}
          </NativeSelect>
        </div>}>
        <div className="scroll-thin overflow-x-auto">
          <table className="w-full min-w-[900px] text-[13px]">
            <thead><tr className="border-b border-line text-left text-[11.5px] text-ink-3">
              <th className="w-8" /><th className="py-2 pr-3 font-medium">Question</th><th className="px-3 py-2 font-medium">Category</th><th className="px-3 py-2 font-medium">Result</th>
              <th className="px-3 py-2 text-right font-medium">1st rel. rank</th><th className="px-3 py-2 text-right font-medium">MRR</th><th className="px-3 py-2 text-right font-medium">nDCG@5</th>
              <th className="px-3 py-2 font-medium">Behaviour</th><th className="py-2 pr-3 pl-3 text-right font-medium">Latency</th>
            </tr></thead>
            <tbody>{results.map((x: any) => <CaseRow key={x.id} r={{ ...x, run_as_role: r.run_as_role }} />)}</tbody>
          </table>
          {results.length === 0 && <p className="p-4 text-[13px] text-ink-2">No cases match.</p>}
        </div>
      </Panel>
      <details className="rounded-lg border border-line bg-panel">
        <summary className="cursor-pointer px-4 py-3 font-heading text-[13.5px] font-semibold text-ink">Configuration snapshot</summary>
        <div className="grid gap-4 border-t border-line p-4 md:grid-cols-2">
          <KV items={Object.entries(r.config).map(([k, v]) => [k.replace(/_/g, " "), <Mono key={k}>{String(v)}</Mono>])} />
          {r.index && <KV items={Object.entries(r.index).map(([k, v]) => [`index ${k.replace(/_/g, " ")}`, <Mono key={k}>{String(v)}</Mono>])} />}
        </div>
      </details>
      <NewRunDialog open={rerun} onOpenChange={setRerun} pipelineId={r.pipeline_id} datasetId={r.dataset_id} />
    </div>
  );
}
