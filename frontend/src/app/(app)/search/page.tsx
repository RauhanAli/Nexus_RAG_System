"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Filter, History, Loader2, Search, Sparkles, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { AnswerPanel, EvidenceList, PipelineTrace } from "@/components/nexus/search-parts";
import { ErrorNote, Field, Loading, NativeSelect, Notice, Panel, Tag } from "@/components/nexus/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Switch } from "@/components/ui/switch";
import { api } from "@/lib/api";
import { fmtMs, timeAgo } from "@/lib/format";
import { useSession, wsKey } from "@/lib/session";
import { cn } from "@/lib/utils";

type Filters = { source_ids: string[]; source_types: string[]; date_from: string; date_to: string };
const EMPTY: Filters = { source_ids: [], source_types: [], date_from: "", date_to: "" };
// Module-level so React strict-mode double effects do not run the deep-linked query twice.
let lastAutoQuery = "";
const CATEGORY_LABEL: Record<string, string> = { exact: "Exact fact", semantic: "Paraphrased", multi_document: "Multi-document", conflicting: "Conflicting sources", outdated: "Outdated policy", permission: "Restricted", no_evidence: "Not in corpus" };

function FiltersPopover({ value, onChange }: { value: Filters; onChange: (f: Filters) => void }) {
  const sources = useQuery({ queryKey: wsKey("sources"), queryFn: () => api("/sources") });
  const count = value.source_ids.length + value.source_types.length + (value.date_from ? 1 : 0) + (value.date_to ? 1 : 0);
  const toggle = (k: "source_ids" | "source_types", v: string) =>
    onChange({ ...value, [k]: value[k].includes(v) ? value[k].filter((x) => x !== v) : [...value[k], v] });
  return (
    <Popover>
      <PopoverTrigger render={<Button variant="outline" size="sm" className="h-9" />}>
        <Filter /> Filters {count > 0 && <span className="rounded bg-teal/20 px-1 font-mono text-[10.5px] text-teal">{count}</span>}
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 space-y-4">
        <div>
          <div className="mb-1.5 text-[12px] font-medium text-ink-2">Sources</div>
          <div className="flex flex-wrap gap-1.5">
            {sources.data?.data?.filter((s: any) => s.document_count > 0).map((s: any) => (
              <button key={s.id} onClick={() => toggle("source_ids", s.id)}
                className={cn("rounded border px-2 py-0.5 text-[12px]", value.source_ids.includes(s.id) ? "border-teal bg-teal/15 text-teal" : "border-line text-ink-2 hover:border-line-strong")}>{s.name}</button>
            ))}
          </div>
        </div>
        <div>
          <div className="mb-1.5 text-[12px] font-medium text-ink-2">Document type</div>
          <div className="flex flex-wrap gap-1.5">
            {["pdf", "docx", "md", "txt", "csv", "url"].map((t) => (
              <button key={t} onClick={() => toggle("source_types", t)}
                className={cn("rounded border px-2 py-0.5 font-mono text-[11.5px]", value.source_types.includes(t) ? "border-teal bg-teal/15 text-teal" : "border-line text-ink-2 hover:border-line-strong")}>{t}</button>
            ))}
          </div>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Uploaded from"><Input type="date" value={value.date_from} onChange={(e) => onChange({ ...value, date_from: e.target.value })} className="h-8" /></Field>
          <Field label="Uploaded to"><Input type="date" value={value.date_to} onChange={(e) => onChange({ ...value, date_to: e.target.value })} className="h-8" /></Field>
        </div>
        {count > 0 && <Button variant="ghost" size="sm" onClick={() => onChange(EMPTY)}><X /> Clear filters</Button>}
      </PopoverContent>
    </Popover>
  );
}

export default function SearchPage() {
  const { workspace } = useSession();
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState(params.get("q") ?? "");
  const [pipeline, setPipeline] = useState(params.get("pipeline") ?? "");
  const [filters, setFilters] = useState<Filters>(EMPTY);
  const [generate, setGenerate] = useState(true);
  const [active, setActive] = useState<number | null>(null);
  const [showAll, setShowAll] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const requestId = params.get("id");

  const pipelines = useQuery({ queryKey: wsKey("pipelines"), queryFn: () => api("/pipelines") });
  const history = useQuery({ queryKey: wsKey("search-history"), queryFn: () => api("/search/history?page_size=30") });
  const suggestions = useQuery({ queryKey: wsKey("search-suggestions"), queryFn: () => api("/search/suggestions") });
  const past = useQuery({ queryKey: wsKey("search", requestId), queryFn: () => api(`/search/${requestId}`), enabled: !!requestId });

  const run = useMutation({
    mutationFn: (q: string) => {
      const f: any = {};
      if (filters.source_ids.length) f.source_ids = filters.source_ids;
      if (filters.source_types.length) f.source_types = filters.source_types;
      if (filters.date_from) f.date_from = new Date(filters.date_from).toISOString();
      if (filters.date_to) f.date_to = new Date(filters.date_to + "T23:59:59").toISOString();
      return api("/search", { body: { query: q, pipeline_id: pipeline || undefined, filters: Object.keys(f).length ? f : undefined, generate } });
    },
    onSuccess: (r: any) => {
      setActive(null);
      qc.setQueryData(wsKey("search", r.id), r);
      qc.invalidateQueries({ queryKey: wsKey("search-history") });
      router.replace(`${pathname}?id=${r.id}`, { scroll: false });
    },
  });

  // Deep link: /search?q=… runs immediately (used by the command palette).
  useEffect(() => {
    const q = params.get("q");
    if (q && q !== lastAutoQuery) { lastAutoQuery = q; run.mutate(q); }
  }, [params]);

  useEffect(() => { if (past.data && !query) setQuery(past.data.query); }, [past.data]);

  const res = run.isPending ? null : (run.data && run.data.id === requestId ? run.data : past.data);
  const usable = (pipelines.data?.data ?? []).filter((p: any) => p.usable);
  const selected = pipelines.data?.data?.find((p: any) => p.id === pipeline) ?? pipelines.data?.data?.find((p: any) => p.is_default);

  function submit(e?: React.FormEvent) {
    e?.preventDefault();
    if (query.trim()) run.mutate(query.trim());
  }
  function onCite(m: number) {
    setActive(m);
    setShowAll(false);
    requestAnimationFrame(() => document.querySelector(`[data-marker="${m}"]`)?.scrollIntoView({ block: "nearest", behavior: "smooth" }));
  }

  const HistoryList = (
    <ul className="space-y-0.5">
      {history.data?.data?.length === 0 && <li className="px-2 py-3 text-[12.5px] text-ink-3">Your searches appear here.</li>}
      {history.data?.data?.map((h: any) => (
        <li key={h.id}>
          <Link href={`/search?id=${h.id}`} onClick={() => { setQuery(h.query); setHistoryOpen(false); }}
            className={cn("block rounded-md px-2 py-1.5 text-[12.5px] hover:bg-white/[0.04]", h.id === requestId && "bg-white/[0.06]")}>
            <span className="line-clamp-2 text-ink">{h.query}</span>
            <span className="mt-0.5 flex items-center gap-1.5 text-[10.5px] text-ink-3">
              {timeAgo(h.created_at)} · {fmtMs(h.latency_ms)} {h.abstained && <span className="text-amber">· abstained</span>}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );

  return (
    <div className="grid gap-6 xl:grid-cols-[220px_minmax(0,1fr)]">
      <aside className="hidden xl:block">
        <div className="sticky top-20">
          <div className="eyebrow mb-2 flex items-center gap-1.5 px-2"><History className="size-3" /> History</div>
          <div className="scroll-thin max-h-[calc(100dvh-9rem)] overflow-y-auto">{HistoryList}</div>
        </div>
      </aside>

      <div className="min-w-0 space-y-5">
        <div>
          <div className="flex items-center justify-between gap-3">
            <h1 className="font-heading text-[26px] font-semibold text-ink">Search Playground</h1>
            <Popover open={historyOpen} onOpenChange={setHistoryOpen}>
              <PopoverTrigger render={<Button variant="ghost" size="sm" className="xl:hidden" />}><History /> History</PopoverTrigger>
              <PopoverContent align="end" className="scroll-thin max-h-96 w-80 overflow-y-auto">{HistoryList}</PopoverContent>
            </Popover>
          </div>
          <p className="mt-1 text-sm text-ink-2">Ask a question in plain language. Answers cite the exact passages they rely on, and every retrieval stage is shown with its real scores and timings.</p>
        </div>

        <form onSubmit={submit} className="rounded-lg border border-line-strong bg-panel p-2 focus-within:border-teal/60">
          <div className="flex items-center gap-2">
            <Search className="ml-2 size-5 shrink-0 text-ink-3" />
            <input ref={input} value={query} onChange={(e) => setQuery(e.target.value)} placeholder={`Ask ${workspace.name}…`}
              aria-label="Question" data-testid="search-input"
              className="h-11 min-w-0 flex-1 bg-transparent text-[16px] text-ink outline-none placeholder:text-ink-3" />
            <Button type="submit" className="h-9 px-4" disabled={!query.trim() || run.isPending} data-testid="search-submit">
              {run.isPending ? <Loader2 className="animate-spin" /> : <ArrowRight />} Ask
            </Button>
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-2 border-t border-line px-1 pt-2">
            <NativeSelect aria-label="Retrieval pipeline" value={pipeline} onChange={(e) => setPipeline(e.target.value)} className="h-9 max-w-[280px]">
              <option value="">Default pipeline{pipelines.data ? ` (${pipelines.data.data.find((p: any) => p.is_default)?.name})` : ""}</option>
              {usable.filter((p: any) => !p.is_default).map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </NativeSelect>
            {selected && <Tag className="hidden sm:inline-flex">{selected.mode}</Tag>}
            <FiltersPopover value={filters} onChange={setFilters} />
            <label className="ml-auto flex items-center gap-2 text-[12.5px] text-ink-2">
              <Switch checked={generate} onCheckedChange={setGenerate} /> Generate answer
            </label>
          </div>
        </form>

        {run.error && <ErrorNote error={run.error} />}

        {!res && !run.isPending && !requestId && (
          <Panel title={<span className="flex items-center gap-1.5"><Sparkles className="size-3.5 text-teal" /> Try a question from the evaluation set</span>}
            subtitle="Each one exercises a different retrieval challenge">
            <div className="grid gap-2 sm:grid-cols-2">
              {suggestions.data?.map((s: any) => (
                <button key={s.query} onClick={() => { setQuery(s.query); run.mutate(s.query); }}
                  className="rounded-md border border-line px-3 py-2 text-left text-[13px] text-ink hover:border-teal/40 hover:bg-white/[0.02]">
                  <span className="eyebrow mb-0.5 block text-[10px]">{CATEGORY_LABEL[s.category] ?? s.category}</span>
                  {s.query}
                </button>
              ))}
            </div>
          </Panel>
        )}

        {(run.isPending || (requestId && past.isPending && !res)) && <Loading label={run.isPending ? "Retrieving, reranking and composing an answer" : "Loading"} />}

        {res && (
          <div className="grid gap-4 2xl:grid-cols-[minmax(0,1fr)_400px] lg:grid-cols-[minmax(0,1fr)_360px]">
            <div className="min-w-0 space-y-4">
              {res.rewritten_query && res.rewritten_query !== res.normalized_query && (
                <p className="text-[12px] text-ink-3">Searched as: <span className="font-mono text-ink-2">{res.rewritten_query}</span></p>
              )}
              {res.answer ? <AnswerPanel key={res.id} res={res} active={active} onCite={onCite} /> :
                <Notice tone="neutral">Answer generation was off for this request; showing retrieval results only.</Notice>}
              <Panel title={showAll ? `All candidates (${res.results.length})` : `Evidence in context (${res.results.filter((r: any) => r.in_context).length})`}
                subtitle={showAll ? "Every chunk that reached fusion, with per-stage scores and ranks" : "Passages sent to the answer generator, in final rank order"}
                actions={<button onClick={() => setShowAll((v) => !v)} className="text-[12px] text-teal hover:underline">{showAll ? "Only in-context" : "Show all candidates"}</button>}>
                <EvidenceList res={res} active={active} showAll={showAll} />
              </Panel>
            </div>
            <div className="space-y-4">
              <Panel title="Pipeline trace" subtitle={`${res.pipeline_name} · v${res.pipeline_version} · ${res.mode}`}>
                <PipelineTrace res={res} />
              </Panel>
              <Panel title="Usage">
                <dl className="grid grid-cols-2 gap-3 text-[12.5px]">
                  {[["Prompt tokens", res.usage?.prompt_tokens], ["Completion tokens", res.usage?.completion_tokens], ["Embedding tokens", res.usage?.embedding_tokens],
                    ["Est. cost", res.usage ? `$${res.usage.estimated_cost_usd.toFixed(5)}` : "—"]].map(([k, v]) => (
                    <div key={k as string}><dt className="text-ink-3">{k}</dt><dd className="font-mono tabular text-ink">{v ?? "—"}</dd></div>
                  ))}
                </dl>
                <p className="mt-2 text-[11px] text-ink-3">Local models report zero API tokens and cost. Costs use the provider price table in the backend.</p>
              </Panel>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
