"use client";

import { AlertTriangle, ArrowUpRight, Check, CheckCircle2, CircleSlash, Copy, ShieldAlert, ThumbsDown, ThumbsUp } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { api } from "@/lib/api";
import { fmtMs, fmtNum, fmtScore } from "@/lib/format";
import { cn } from "@/lib/utils";
import { Mono, Tag } from "./ui";

export const STAGES: { key: string; label: string; group: string; why: string }[] = [
  { key: "query.process", label: "Query processing", group: "Query", why: "Normalisation and rule-based abbreviation expansion" },
  { key: "query.embed", label: "Query embedding", group: "Query", why: "Dense vector for the query" },
  { key: "retrieve.dense", label: "Dense search", group: "Retrieve", why: "pgvector HNSW cosine search" },
  { key: "retrieve.sparse", label: "BM25 search", group: "Retrieve", why: "Okapi BM25 over PostgreSQL full-text index" },
  { key: "retrieve.fusion", label: "Fusion", group: "Retrieve", why: "Combines dense and BM25 rankings" },
  { key: "retrieve.rerank", label: "Reranking", group: "Retrieve", why: "Cross-encoder rescoring of fused candidates" },
  { key: "context.assemble", label: "Context assembly", group: "Context", why: "ACL re-check, dedupe and token budget" },
  { key: "generate.answer", label: "Answer generation", group: "Generate", why: "Grounded answer from the assembled context" },
  { key: "citations.verify", label: "Citation verification", group: "Generate", why: "Citations resolved against real chunk IDs" },
];

function pages(r: any) {
  if (r.page_start == null) return null;
  return r.page_start === r.page_end ? `p. ${r.page_start}` : `pp. ${r.page_start}–${r.page_end}`;
}

export function AnswerPanel({ res, active, onCite }: { res: any; active: number | null; onCite: (m: number) => void }) {
  const a = res.answer;
  const [copied, setCopied] = useState(false);
  const [rating, setRating] = useState<string | null>(res.feedback);
  if (!a) return null;

  async function copy() {
    const cites = a.citations.map((c: any) => `[${c.marker}] ${c.document_title}${pages(c) ? `, ${pages(c)}` : ""}`).join("\n");
    await navigator.clipboard.writeText(`${a.text}\n\nSources:\n${cites}`);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }
  async function rate(r: "up" | "down") {
    try {
      await api(`/search/${res.id}/feedback`, { body: { rating: r } });
      setRating(r);
      toast.success("Feedback recorded");
    } catch (e: any) {
      toast.error(e.message);
    }
  }

  const g = a.grounding;
  return (
    <section className="rounded-lg border border-line bg-panel" aria-label="Answer">
      <header className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5">
        <h2 className="font-heading text-[13.5px] font-semibold text-ink">Answer</h2>
        {a.abstained ? <Tag tone="amber">abstained</Tag> : g && (
          <Tooltip>
            <TooltipTrigger render={<span />}>
              <Tag tone={g.status === "grounded" ? "teal" : "amber"}>
                {g.status === "grounded" ? <CheckCircle2 className="size-3" /> : <AlertTriangle className="size-3" />}
                {g.status} · {g.supported}/{g.claims} supported
              </Tag>
            </TooltipTrigger>
            <TooltipContent className="max-w-xs">
              Each sentence is checked against the passages it cites (lexical overlap). Supported ≥ 0.6, partial ≥ 0.3. {g.invalid_markers_removed > 0 && `${g.invalid_markers_removed} invalid citation marker(s) were removed.`}
            </TooltipContent>
          </Tooltip>
        )}
        <span className="ml-auto flex items-center gap-1">
          <Mono className="mr-2 hidden sm:inline">{a.provider}/{a.model}</Mono>
          <button onClick={copy} className="grid size-7 place-items-center rounded text-ink-3 hover:bg-white/5 hover:text-ink" aria-label="Copy answer with sources">
            {copied ? <Check className="size-3.5 text-teal" /> : <Copy className="size-3.5" />}
          </button>
          <button onClick={() => rate("up")} aria-pressed={rating === "up"} aria-label="Helpful" className={cn("grid size-7 place-items-center rounded hover:bg-white/5", rating === "up" ? "text-teal" : "text-ink-3 hover:text-ink")}><ThumbsUp className="size-3.5" /></button>
          <button onClick={() => rate("down")} aria-pressed={rating === "down"} aria-label="Not helpful" className={cn("grid size-7 place-items-center rounded hover:bg-white/5", rating === "down" ? "text-amber" : "text-ink-3 hover:text-ink")}><ThumbsDown className="size-3.5" /></button>
        </span>
      </header>
      <div className="px-4 py-4">
        {a.abstained ? (
          <div className="flex gap-3">
            <CircleSlash className="mt-0.5 size-5 shrink-0 text-amber" />
            <div>
              <p className="text-[14.5px] leading-relaxed text-ink">{a.text}</p>
              {a.abstain_reason && <p className="mt-1.5 text-[12.5px] text-ink-2">Why: {a.abstain_reason}</p>}
              <p className="mt-1.5 text-[12px] text-ink-3">NEXUS abstains instead of guessing when the retrieved evidence does not support an answer. You can only retrieve documents you have access to.</p>
            </div>
          </div>
        ) : (
          <div className="text-[14.5px] leading-[1.75] text-ink" data-testid="answer-text">
            {(a.sentences?.length ? a.sentences : [{ text: a.text, citations: [], support: null }]).map((s: any, i: number) => (
              <span key={i} className={cn(s.support === "unsupported" && "decoration-amber/70 underline decoration-dotted underline-offset-4")}
                title={s.support === "unsupported" ? "Not supported by the cited passage" : undefined}>
                {s.text.replace(/\s*\[\d+\]/g, "")}
                {s.citations.map((m: number) => (
                  <button key={m} onClick={() => onCite(m)} aria-label={`Citation ${m}`}
                    className={cn("mx-0.5 inline-grid h-[18px] min-w-[18px] -translate-y-0.5 place-items-center rounded px-1 align-middle font-mono text-[10.5px] font-medium transition-colors",
                      active === m ? "bg-teal text-shell" : "bg-teal/15 text-teal hover:bg-teal/30")}>{m}</button>
                ))}{" "}
              </span>
            ))}
          </div>
        )}
        {a.note && <p className="mt-3 text-[11.5px] text-ink-3">{a.note}{a.skipped_reason ? ` · ${a.skipped_reason}` : ""}</p>}
      </div>
      {a.citations?.length > 0 && (
        <ol className="border-t border-line px-4 py-3 space-y-1.5">
          {a.citations.map((c: any) => (
            <li key={c.marker} id={`cite-${c.marker}`}>
              <button onClick={() => onCite(c.marker)} className={cn("flex w-full items-start gap-2 rounded px-1.5 py-1 text-left text-[12.5px] transition-colors",
                active === c.marker ? "bg-teal/10" : "hover:bg-white/[0.03]")}>
                <span className="mt-px font-mono text-[11px] text-teal">[{c.marker}]</span>
                <span className="min-w-0 flex-1">
                  <span className="text-ink">{c.document_title}</span>
                  {pages(c) && <span className="text-ink-2"> · {pages(c)}</span>}
                  {c.section && <span className="text-ink-3"> · {c.section}</span>}
                </span>
                {c.verified ? <Tag tone="teal">verified</Tag> : <Tag tone="danger">unverified</Tag>}
              </button>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function Score({ label, value, rank, digits = 3, hint }: { label: string; value: number | null; rank?: number | null; digits?: number; hint: string }) {
  return (
    <Tooltip>
      <TooltipTrigger render={<div className="min-w-0" />}>
        <div className="text-[10.5px] text-ink-3">{label}</div>
        <div className="font-mono text-[12px] tabular text-ink">{value == null ? <span className="text-ink-3">—</span> : value.toFixed(digits)}
          {rank != null && <span className="ml-1 text-[10.5px] text-ink-3">#{rank}</span>}</div>
      </TooltipTrigger>
      <TooltipContent className="max-w-xs">{hint}</TooltipContent>
    </Tooltip>
  );
}

export function EvidenceList({ res, active, showAll }: { res: any; active: number | null; showAll: boolean }) {
  const rows = (res.results ?? []).filter((r: any) => showAll || r.in_context);
  if (!rows.length) return <p className="py-6 text-center text-[13px] text-ink-2">No passages were retrieved.</p>;
  return (
    <ol className="space-y-2">
      {rows.map((r: any) => (
        <li key={r.chunk_id} data-marker={r.context_marker}
          className={cn("rounded-md border bg-shell-2/60 p-3 transition-colors", active != null && r.context_marker === active ? "border-teal/70 bg-teal/[0.06]" : "border-line",
            !r.in_context && "opacity-75")}>
          <div className="flex items-start gap-2">
            <span className={cn("mt-0.5 grid h-5 min-w-5 place-items-center rounded px-1 font-mono text-[10.5px]", r.context_marker ? "bg-teal/15 text-teal" : "bg-white/[0.06] text-ink-3")}>
              {r.context_marker ?? r.final_rank ?? "–"}
            </span>
            <div className="min-w-0 flex-1">
              <Link href={`/documents/${r.document_id}?chunk=${r.chunk_id}`} className="group inline-flex max-w-full items-center gap-1 text-[13px] font-medium text-ink hover:text-teal">
                <span className="truncate">{r.document_title}</span><ArrowUpRight className="size-3 shrink-0 opacity-0 group-hover:opacity-100" />
              </Link>
              <div className="mt-0.5 flex flex-wrap items-center gap-1">
                <Tag>{r.source_type}</Tag>
                {pages(r) && <Tag>{pages(r)}</Tag>}
                {r.section && <Tag className="max-w-[260px] truncate">{r.section}</Tag>}
                {r.superseded && <Tag tone="amber">superseded</Tag>}
                {r.document_date && <Tag>{r.document_date}</Tag>}
                {!r.in_context && r.excluded_reason && <Tag tone="neutral">excluded: {r.excluded_reason}</Tag>}
              </div>
            </div>
          </div>
          <p className="mt-2 line-clamp-3 text-[12.5px] leading-relaxed text-ink-2">{r.snippet}</p>
          <div className="mt-2.5 grid grid-cols-4 gap-2 border-t border-line pt-2">
            <Score label="Dense cos" value={r.dense_score} rank={r.dense_rank} hint="Cosine similarity between query and chunk embeddings (pgvector). Higher is more similar." />
            <Score label="BM25" value={r.bm25_score} rank={r.bm25_rank} digits={2} hint="Okapi BM25 score (k1, b from the pipeline). Unbounded; compare within a query only." />
            <Score label="Fusion" value={r.fusion_score} rank={r.fusion_rank} digits={4} hint="Reciprocal Rank Fusion: Σ 1/(k + rank). Only ranks matter, not raw scores." />
            <Score label="Rerank" value={r.rerank_score} rank={r.rerank_rank} hint="Cross-encoder relevance probability (max over sentence windows)." />
          </div>
          {r.matched_terms?.length > 0 && (
            <div className="mt-2 flex flex-wrap items-center gap-1 text-[10.5px] text-ink-3">BM25 terms:
              {r.matched_terms.slice(0, 10).map((t: string) => <span key={t} className="rounded bg-white/[0.05] px-1 font-mono text-ink-2">{t}</span>)}
            </div>
          )}
        </li>
      ))}
    </ol>
  );
}

function detailText(key: string, d: any): string | null {
  if (!d) return null;
  switch (key) {
    case "query.process": return d.expansions?.length ? `expanded: ${d.expansions.join(", ")}` : `method: ${d.method}`;
    case "query.embed": return `${d.provider} · ${d.model?.split("/").pop()} · ${d.dim}d`;
    case "retrieve.dense": return `${d.hits}/${d.top_k} hits · top ${fmtScore(d.top_score)}`;
    case "retrieve.sparse": return `${d.hits}/${d.top_k} hits · k1 ${d.k1} b ${d.b}`;
    case "retrieve.fusion": return `${d.strategy}${d.strategy === "rrf" ? ` k=${d.rrf_k}` : ""} · ${d.candidates} candidates · ${d.overlap_dense_sparse} overlap`;
    case "retrieve.rerank": return `${d.model?.split("/").pop()} · ${d.inputs} inputs · ${d.pairs_scored} pairs`;
    case "context.assemble": return `${d.passages} passages · ${fmtNum(d.tokens)}/${fmtNum(d.budget)} tokens${d.dropped_unauthorized ? ` · ${d.dropped_unauthorized} dropped (ACL)` : ""}${d.dropped_duplicates ? ` · ${d.dropped_duplicates} dupes` : ""}`;
    default: return null;
  }
}

export function PipelineTrace({ res }: { res: any }) {
  const t = res.stage_timings?.timings_ms ?? {};
  const st = res.stage_timings?.stages ?? {};
  const total = res.latency_ms || Object.values(t).reduce((a: number, b: any) => a + b, 0);
  const max = Math.max(1, ...Object.values(t).map(Number));
  return (
    <div>
      <ol className="space-y-2.5">
        {STAGES.map((s) => {
          const ms = t[s.key];
          const measured = ms !== undefined;
          const detail = detailText(s.key, st[s.key]) ?? (s.key === "generate.answer" && res.answer ? `${res.answer.provider}/${res.answer.model}` : null);
          return (
            <li key={s.key} className="text-[12px]">
              <div className="flex items-baseline justify-between gap-3">
                <Tooltip>
                  <TooltipTrigger render={<span className={cn("truncate", measured ? "text-ink" : "text-ink-3")} />}>{s.label}</TooltipTrigger>
                  <TooltipContent>{s.why}</TooltipContent>
                </Tooltip>
                <span className={cn("shrink-0 font-mono tabular", measured ? "text-ink" : "text-ink-3")}>{measured ? fmtMs(ms) : "not run"}</span>
              </div>
              {measured && (
                <>
                  <div className="mt-1 h-1.5 rounded-full bg-white/[0.05]"><div className="h-full rounded-full bg-teal-deep" style={{ width: `${Math.max(1.5, (ms / max) * 100)}%` }} /></div>
                  {detail && <div className="mt-0.5 truncate font-mono text-[10.5px] text-ink-3" title={detail}>{detail}</div>}
                </>
              )}
            </li>
          );
        })}
      </ol>
      <div className="mt-3 flex items-center justify-between border-t border-line pt-2.5 text-[12px]">
        <span className="text-ink-2">End-to-end <span className="text-ink-3">(includes persistence & overhead)</span></span>
        <span className="font-mono tabular text-ink">{fmtMs(total)}</span>
      </div>
      {st.lifecycle?.demoted_superseded > 0 && (
        <p className="mt-2 flex items-center gap-1.5 text-[11.5px] text-ink-2"><ShieldAlert className="size-3.5 text-amber" /> {st.lifecycle.demoted_superseded} superseded document chunk(s) ranked below current versions.</p>
      )}
      {res.trace_id && (
        <Link href={`/observability/traces/${res.trace_id}`} className="mt-2 inline-flex items-center gap-1 font-mono text-[11.5px] text-teal hover:underline">
          OpenTelemetry trace {res.trace_id.slice(0, 12)}… <ArrowUpRight className="size-3" />
        </Link>
      )}
    </div>
  );
}
