"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Hammer, Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { api } from "@/lib/api";
import { fmtNum } from "@/lib/format";
import { useSession, wsKey } from "@/lib/session";
import { cn } from "@/lib/utils";
import { ErrorNote, Field, NativeSelect, Notice, Panel, Tag } from "./ui";

type Cfg = Record<string, any>;

function Num({ label, value, onChange, step = 1, min, max, hint, disabled }: { label: string; value: number; onChange: (v: number) => void; step?: number; min?: number; max?: number; hint?: string; disabled?: boolean }) {
  return (
    <Field label={label} hint={hint}>
      <Input type="number" value={value} step={step} min={min} max={max} disabled={disabled} className="h-8 font-mono"
        onChange={(e) => onChange(e.target.value === "" ? 0 : Number(e.target.value))} />
    </Field>
  );
}

function Toggle({ label, checked, onChange, hint }: { label: string; checked: boolean; onChange: (v: boolean) => void; hint?: string }) {
  return (
    <label className="flex items-start justify-between gap-3 rounded-md border border-line px-3 py-2">
      <span><span className="block text-[13px] text-ink">{label}</span>{hint && <span className="block text-[11.5px] text-ink-3">{hint}</span>}</span>
      <Switch checked={checked} onCheckedChange={onChange} />
    </label>
  );
}

function Section({ n, title, children, hint }: { n: number; title: string; children: React.ReactNode; hint?: string }) {
  return (
    <Panel title={<span className="flex items-center gap-2"><span className="grid size-5 place-items-center rounded bg-teal/15 font-mono text-[10.5px] text-teal">{n}</span>{title}</span>} subtitle={hint}>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{children}</div>
    </Panel>
  );
}

export function PipelineEditor({ initial }: { initial?: any }) {
  const router = useRouter();
  const qc = useQueryClient();
  const { can } = useSession();
  const catalog = useQuery({ queryKey: wsKey("catalog"), queryFn: () => api("/pipelines/catalog") });
  const [name, setName] = useState(initial?.name ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  const [note, setNote] = useState("");
  const [cfg, setCfg] = useState<Cfg | null>(initial?.config ?? null);
  const [index, setIndex] = useState<Cfg | null>(initial ? { chunk_size: initial.index.chunk_size, chunk_overlap: initial.index.chunk_overlap,
    embedding_provider: initial.index.embedding_provider, embedding_model: initial.index.embedding_model } : null);
  const [confirm, setConfirm] = useState(false);

  useEffect(() => {
    if (catalog.data && !cfg) setCfg({ ...catalog.data.defaults, rerank_provider: "local", rerank_model: catalog.data.rerank_models.local?.[0]?.model ?? null });
    if (catalog.data && !index) setIndex({ ...catalog.data.index_defaults });
  }, [catalog.data]);

  const impact = useQuery({
    queryKey: wsKey("impact", index, initial?.id),
    queryFn: () => api("/pipelines/impact", { body: { index, pipeline_id: initial?.id } }),
    enabled: !!index, placeholderData: (p) => p,
  });

  const save = useMutation({
    mutationFn: async (build: boolean) => {
      const body = { name, description, index, config: cfg, change_note: note };
      const p = initial ? await api(`/pipelines/${initial.id}`, { method: "PUT", body }) : await api("/pipelines", { body });
      if (build && p.index.status !== "ready" && p.index.status !== "building") await api(`/indexes/${p.index.id}/build`, { method: "POST" });
      return p;
    },
    onSuccess: (p: any, build) => {
      toast.success(initial ? `Saved as version ${p.current_version}` : "Pipeline created");
      if (build) toast.message("Index build started — progress is shown on the pipeline page");
      qc.invalidateQueries();
      setConfirm(false);
      router.push(`/pipelines/${p.id}`);
    },
    onError: (e) => { toast.error(e.message); setConfirm(false); },
  });

  if (!cfg || !index || !catalog.data) return null;
  const c = catalog.data;
  const set = (k: string) => (v: any) => setCfg({ ...cfg, [k]: v });
  const setI = (k: string) => (v: any) => setIndex({ ...index, [k]: v });
  const provOk = (p: string) => c.providers[p]?.configured;
  const providerOptions = (kind: string, list: string[]) => list.map((p) => (
    <option key={p} value={p} disabled={!provOk(p)}>{p}{!provOk(p) ? " — not configured" : ""}</option>
  ));
  const imp = impact.data;
  const needsBuild = imp?.requires_reindex;

  function submit() {
    if (needsBuild) setConfirm(true);
    else save.mutate(false);
  }

  return (
    <div className="space-y-4">
      <Panel title="Identity">
        <div className="grid gap-3 md:grid-cols-2">
          <Field label="Name"><Input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Hybrid + Rerank, 300-token chunks" /></Field>
          <Field label={initial ? "Change note (recorded with the new version)" : "Description"}>
            {initial ? <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="What changed and why" /> :
              <Input value={description} onChange={(e) => setDescription(e.target.value)} placeholder="What this pipeline is for" />}
          </Field>
        </div>
      </Panel>

      <Panel title={<span className="flex items-center gap-2">Index settings <Tag tone="amber">requires reindex when changed</Tag></span>}
        subtitle="Chunking and embeddings are baked into a knowledge index. Changing them selects (or creates) a different index, which must be built before the pipeline can serve queries.">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Num label="Chunk size (tokens)" value={index.chunk_size} onChange={setI("chunk_size")} min={64} max={2000} step={10} />
          <Num label="Chunk overlap (tokens)" value={index.chunk_overlap} onChange={setI("chunk_overlap")} min={0} max={500} step={5} />
          <Field label="Embedding provider">
            <NativeSelect value={index.embedding_provider} onChange={(e) => setIndex({ ...index, embedding_provider: e.target.value, embedding_model: c.embedding_models[e.target.value]?.[0]?.model })}>
              {providerOptions("embedding", Object.keys(c.embedding_models))}
            </NativeSelect>
          </Field>
          <Field label="Embedding model">
            <NativeSelect value={index.embedding_model} onChange={(e) => setI("embedding_model")(e.target.value)}>
              {(c.embedding_models[index.embedding_provider] ?? []).map((m: any) => <option key={m.model} value={m.model}>{m.model} · {m.dim}d</option>)}
            </NativeSelect>
          </Field>
        </div>
        {imp && (
          <div className={cn("mt-3 rounded-md border px-3 py-2.5 text-[12.5px]", needsBuild ? "border-amber/30 bg-amber/[0.06]" : "border-teal/25 bg-teal/[0.05]")} data-testid="impact">
            <div className="flex items-center gap-2 font-medium">
              {needsBuild ? <AlertTriangle className="size-4 text-amber" /> : <CheckCircle2 className="size-4 text-teal" />}
              <span className={needsBuild ? "text-amber" : "text-teal"}>
                {needsBuild ? (imp.index_exists ? `Index “${imp.index.name}” exists but is ${imp.index.status}` : "A new index is required") : `Uses ready index “${imp.index?.name}”`}
              </span>
            </div>
            {needsBuild && (
              <ul className="mt-1.5 grid gap-x-6 gap-y-0.5 text-ink-2 sm:grid-cols-3">
                <li>Documents to re-chunk: <span className="font-mono text-ink">{fmtNum(imp.documents_affected)}</span></li>
                <li>Estimated chunks: <span className="font-mono text-ink">~{fmtNum(imp.estimated_chunks)}</span></li>
                <li>Embedding tokens: <span className="font-mono text-ink">~{fmtNum(imp.estimated_embedding_tokens)}</span></li>
              </ul>
            )}
            {imp.index_changes?.length > 0 && (
              <div className="mt-1.5 flex flex-wrap gap-1.5">{imp.index_changes.map((ch: any) => <Tag key={ch.field} tone="amber">{ch.field}: {String(ch.from)} → {String(ch.to)}</Tag>)}</div>
            )}
          </div>
        )}
      </Panel>

      <Section n={1} title="Query processing">
        <Field label="Query rewrite" hint="rules: normalise and expand known abbreviations (PTO, SSO…). llm is reserved for a configured LLM.">
          <NativeSelect value={cfg.query_rewrite} onChange={(e) => set("query_rewrite")(e.target.value)}>
            <option value="none">none</option><option value="rules">rules</option><option value="llm" disabled>llm (not implemented)</option>
          </NativeSelect>
        </Field>
      </Section>
      <Section n={2} title="Dense retrieval" hint="pgvector HNSW cosine search over chunk embeddings.">
        <Toggle label="Enabled" checked={cfg.dense_enabled} onChange={set("dense_enabled")} />
        <Num label="Top-k" value={cfg.dense_top_k} onChange={set("dense_top_k")} min={1} max={200} disabled={!cfg.dense_enabled} />
        <Num label="Similarity threshold" value={cfg.similarity_threshold} onChange={set("similarity_threshold")} step={0.05} min={0} max={1} disabled={!cfg.dense_enabled} hint="Drop hits below this cosine similarity." />
      </Section>
      <Section n={3} title="Sparse retrieval (BM25)" hint="Okapi BM25 computed over PostgreSQL full-text positions.">
        <Toggle label="Enabled" checked={cfg.sparse_enabled} onChange={set("sparse_enabled")} />
        <Num label="Top-k" value={cfg.bm25_top_k} onChange={set("bm25_top_k")} min={1} max={200} disabled={!cfg.sparse_enabled} />
        <div className="grid grid-cols-2 gap-3">
          <Num label="k1" value={cfg.bm25_k1} onChange={set("bm25_k1")} step={0.1} min={0} max={3} disabled={!cfg.sparse_enabled} />
          <Num label="b" value={cfg.bm25_b} onChange={set("bm25_b")} step={0.05} min={0} max={1} disabled={!cfg.sparse_enabled} />
        </div>
      </Section>
      {!cfg.dense_enabled && !cfg.sparse_enabled && <ErrorNote error="Enable at least one of dense or sparse retrieval." />}
      <Section n={4} title="Fusion" hint="Only used when both dense and BM25 are enabled.">
        <Field label="Strategy" hint="RRF uses ranks only, so it needs no score calibration; weighted uses min-max normalised scores.">
          <NativeSelect value={cfg.fusion_strategy} onChange={(e) => set("fusion_strategy")(e.target.value)}>
            <option value="rrf">Reciprocal Rank Fusion</option><option value="weighted">Weighted score fusion</option>
          </NativeSelect>
        </Field>
        <Num label="RRF k" value={cfg.rrf_k} onChange={set("rrf_k")} min={1} max={1000} />
        <div className="grid grid-cols-2 gap-3">
          <Num label="Dense weight" value={cfg.dense_weight} onChange={set("dense_weight")} step={0.1} min={0} max={10} />
          <Num label="BM25 weight" value={cfg.sparse_weight} onChange={set("sparse_weight")} step={0.1} min={0} max={10} />
        </div>
      </Section>
      <Section n={5} title="Reranking" hint="A cross-encoder reads query and passage together; slower but much more precise than bi-encoder similarity.">
        <Field label="Provider">
          <NativeSelect value={cfg.rerank_provider} onChange={(e) => setCfg({ ...cfg, rerank_provider: e.target.value, rerank_model: c.rerank_models[e.target.value]?.[0]?.model ?? null })}>
            {providerOptions("rerank", Object.keys(c.rerank_models))}
          </NativeSelect>
        </Field>
        <Field label="Model">
          <NativeSelect value={cfg.rerank_model ?? ""} disabled={cfg.rerank_provider === "none"} onChange={(e) => set("rerank_model")(e.target.value)}>
            {(c.rerank_models[cfg.rerank_provider] ?? []).map((m: any) => <option key={m.model} value={m.model}>{m.model}</option>)}
            {cfg.rerank_provider === "none" && <option value="">—</option>}
          </NativeSelect>
        </Field>
        <Num label="Candidates to rerank" value={cfg.rerank_top_n} onChange={set("rerank_top_n")} min={1} max={100} disabled={cfg.rerank_provider === "none"} />
        <Field label="Granularity" hint="maxp scores sentence windows and keeps the best; robust for long chunks.">
          <NativeSelect value={cfg.rerank_granularity} disabled={cfg.rerank_provider === "none"} onChange={(e) => set("rerank_granularity")(e.target.value)}>
            <option value="maxp">maxp (sentence windows)</option><option value="chunk">whole chunk</option>
          </NativeSelect>
        </Field>
        <Toggle label="Demote superseded documents" checked={cfg.demote_superseded} onChange={set("demote_superseded")} hint="Rank documents marked superseded below current versions." />
      </Section>
      <Section n={6} title="Context construction & evidence gate">
        <Num label="Passages to generator" value={cfg.final_top_k} onChange={set("final_top_k")} min={1} max={30} />
        <Num label="Context token budget" value={cfg.context_token_budget} onChange={set("context_token_budget")} min={200} max={60000} step={100} />
        <Num label="Dedupe threshold (Jaccard)" value={cfg.dedupe_threshold} onChange={set("dedupe_threshold")} step={0.05} min={0.5} max={1} />
        <Num label="Abstain if top rerank score <" value={cfg.abstain_rerank_threshold} onChange={set("abstain_rerank_threshold")} step={0.01} min={0} max={1} hint="Used when a reranker is configured." />
        <Num label="Abstain if top dense score <" value={cfg.abstain_dense_threshold} onChange={set("abstain_dense_threshold")} step={0.01} min={0} max={1} hint="Used when there is no reranker." />
      </Section>
      <Section n={7} title="Answer generation">
        <Field label="Provider" hint="extractive: offline, composes the answer from cited source sentences; no LLM.">
          <NativeSelect value={cfg.generation_provider} onChange={(e) => setCfg({ ...cfg, generation_provider: e.target.value, generation_model: c.generation_models[e.target.value]?.[0]?.model })}>
            {providerOptions("generation", Object.keys(c.generation_models))}
          </NativeSelect>
        </Field>
        <Field label="Model">
          <NativeSelect value={cfg.generation_model} onChange={(e) => set("generation_model")(e.target.value)}>
            {(c.generation_models[cfg.generation_provider] ?? []).map((m: any) => <option key={m.model} value={m.model}>{m.model}</option>)}
          </NativeSelect>
        </Field>
        <Num label="Max output tokens" value={cfg.max_output_tokens} onChange={set("max_output_tokens")} min={64} max={8000} step={50} />
        {cfg.generation_provider === "openai" && <Num label="Temperature" value={cfg.temperature} onChange={set("temperature")} step={0.1} min={0} max={2} />}
        {cfg.generation_provider === "extractive" && <Num label="Min sentence score" value={cfg.extractive_min_score} onChange={set("extractive_min_score")} step={0.05} min={0} max={1} />}
      </Section>

      {save.error && <ErrorNote error={save.error} />}
      <div className="sticky bottom-0 -mx-4 flex items-center justify-end gap-2 border-t border-line bg-shell/95 px-4 py-3 backdrop-blur-sm md:-mx-6 md:px-6 lg:-mx-8 lg:px-8">
        {needsBuild && <span className="mr-auto flex items-center gap-1.5 text-[12.5px] text-amber"><AlertTriangle className="size-3.5" /> Saving will require an index build</span>}
        <Button variant="ghost" onClick={() => router.back()}>Cancel</Button>
        <Button onClick={submit} disabled={!name.trim() || save.isPending || (!cfg.dense_enabled && !cfg.sparse_enabled)} data-testid="pipeline-save">
          {save.isPending && <Loader2 className="animate-spin" />} {initial ? `Save as version ${initial.current_version + 1}` : "Create pipeline"}
        </Button>
      </div>

      <Dialog open={confirm} onOpenChange={setConfirm}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>This change requires reindexing</DialogTitle>
            <DialogDescription render={<div />}>
              <p>The index settings point to {imp?.index_exists ? "an index that is not built yet" : "a new index"}. Nothing is re-processed automatically:
                the pipeline is saved, but it cannot serve searches or evaluations until the index is built.</p>
              <ul className="mt-3 space-y-1 text-ink">
                <li>• {fmtNum(imp?.documents_affected)} documents re-chunked and re-embedded</li>
                <li>• ~{fmtNum(imp?.estimated_chunks)} chunks, ~{fmtNum(imp?.estimated_embedding_tokens)} embedding tokens</li>
                <li>• The current index stays untouched and keeps serving other pipelines</li>
              </ul>
            </DialogDescription>
          </DialogHeader>
          {!can("admin") && <Notice>Only admins can start index builds. Save now and ask an admin to build the index.</Notice>}
          <DialogFooter>
            <Button variant="ghost" onClick={() => setConfirm(false)}>Cancel</Button>
            <Button variant="outline" onClick={() => save.mutate(false)} disabled={save.isPending}>Save without building</Button>
            {can("admin") && <Button onClick={() => save.mutate(true)} disabled={save.isPending} data-testid="save-and-build"><Hammer /> Save and build index</Button>}
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
