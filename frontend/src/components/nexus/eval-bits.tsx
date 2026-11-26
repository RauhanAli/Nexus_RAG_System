"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { api } from "@/lib/api";
import { atLeast, fmtPct, fmtScore } from "@/lib/format";
import { useSession, wsKey } from "@/lib/session";
import { ErrorNote, Field, NativeSelect, Notice } from "./ui";

export const CATEGORY_LABEL: Record<string, string> = {
  exact: "Exact", semantic: "Semantic", multi_document: "Multi-document", conflicting: "Conflicting", outdated: "Outdated",
  permission: "Permission", no_evidence: "No evidence",
};

/** Metric glossary: shown as tooltips so every number explains itself. */
export const METRIC_HELP: Record<string, string> = {
  "hit@5": "Share of answerable cases with at least one relevant document in the top 5.",
  "mrr@10": "Mean reciprocal rank of the first relevant document (top 10).",
  "ndcg@5": "Graded ranking quality: rewards authoritative documents ranked first (top 5).",
  "recall@5": "Share of all labelled relevant documents found in the top 5.",
  "precision@5": "Share of the top 5 documents that are labelled relevant.",
  "evidence_hit@5": "Share of cases where a labelled evidence sentence appears in a top-5 chunk.",
  pass_rate: "Case passes if hit@5, no false abstention, and citations point to labelled sources (or it correctly abstains).",
  citation_precision: "Share of citations that point to labelled relevant documents.",
  citation_support: "Share of answer sentences supported by the passage they cite (lexical check).",
  false_abstention: "Share of answerable cases where the system declined to answer.",
  answer_f1: "Token F1 between the generated answer and the reference answer.",
};

export function fmtMetric(k: string, v: number | null | undefined) {
  if (v == null) return "—";
  return k.includes("rate") || k.startsWith("false_") || k === "accuracy" ? fmtPct(v) : fmtScore(v);
}

export function Delta({ a, b, invert = false, pct = false, ms = false }: { a: number | null | undefined; b: number | null | undefined; invert?: boolean; pct?: boolean; ms?: boolean }) {
  if (a == null || b == null) return <span className="text-ink-3">—</span>;
  const d = b - a;
  if (Math.abs(d) < 1e-9) return <span className="font-mono text-[11.5px] text-ink-3">±0</span>;
  const good = invert ? d < 0 : d > 0;
  return (
    <span className={`font-mono text-[11.5px] tabular ${good ? "text-teal" : "text-danger"}`}>
      {d > 0 ? "▲" : "▼"} {d > 0 ? "+" : "−"}{pct ? `${Math.abs(d * 100).toFixed(1)} pp` : ms ? `${Math.round(Math.abs(d))} ms` : Math.abs(d).toFixed(3)}
    </span>
  );
}

export function NewRunDialog({ open, onOpenChange, pipelineId, datasetId }: { open: boolean; onOpenChange: (o: boolean) => void; pipelineId?: string; datasetId?: string }) {
  const router = useRouter();
  const qc = useQueryClient();
  const { role } = useSession();
  const datasets = useQuery({ queryKey: wsKey("datasets"), queryFn: () => api("/evaluations/datasets"), enabled: open });
  const pipelines = useQuery({ queryKey: wsKey("pipelines"), queryFn: () => api("/pipelines"), enabled: open });
  const settings = useQuery({ queryKey: wsKey("settings"), queryFn: () => api("/settings"), enabled: open });
  const [ds, setDs] = useState(datasetId ?? "");
  const [pl, setPl] = useState(pipelineId ?? "");
  const [asRole, setAsRole] = useState(role);
  const [gen, setGen] = useState(true);
  const [judge, setJudge] = useState("");
  useEffect(() => { if (!ds && datasets.data?.data?.[0]) setDs(datasets.data.data[0].id); }, [datasets.data, ds]);
  useEffect(() => { if (!pl && pipelines.data?.data) setPl(pipelines.data.data.find((p: any) => p.is_default)?.id ?? ""); }, [pipelines.data, pl]);
  const run = useMutation({
    mutationFn: () => api("/evaluations/run", { body: { dataset_id: ds, pipeline_id: pl, run_as_role: asRole, generate_answers: gen, judge_model: judge || null } }),
    onSuccess: (r: any) => { toast.success("Evaluation started"); qc.invalidateQueries(); onOpenChange(false); router.push(`/evaluation/runs/${r.id}`); },
  });
  const prov = settings.data?.providers ?? {};
  const judges = [["openai:gpt-4.1-mini", "openai"]].filter(([, p]) => prov[p]?.configured);
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Run evaluation</DialogTitle>
          <DialogDescription>Runs every case through the pipeline exactly like a real search, then scores retrieval against the labels.</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <Field label="Dataset">
            <NativeSelect value={ds} onChange={(e) => setDs(e.target.value)}>
              {datasets.data?.data?.map((d: any) => <option key={d.id} value={d.id}>{d.name} · {d.case_count} cases</option>)}
            </NativeSelect>
          </Field>
          <Field label="Pipeline">
            <NativeSelect value={pl} onChange={(e) => setPl(e.target.value)}>
              {pipelines.data?.data?.map((p: any) => <option key={p.id} value={p.id} disabled={!p.usable}>{p.name} · v{p.current_version}{!p.usable ? " (not usable)" : ""}</option>)}
            </NativeSelect>
          </Field>
          <Field label="Run as role" hint="Retrieval runs with this role's document access. Permission cases expect abstention for roles that cannot see the source. You can only choose your role or lower.">
            <NativeSelect value={asRole} onChange={(e) => setAsRole(e.target.value)}>
              {["owner", "admin", "member", "viewer"].filter((r) => atLeast(role, r)).map((r) => <option key={r} value={r}>{r}</option>)}
            </NativeSelect>
          </Field>
          <label className="flex items-center justify-between rounded-md border border-line px-3 py-2 text-[13px]">
            <span>Generate answers <span className="block text-[11.5px] text-ink-3">Needed for pass rate, abstention and citation metrics.</span></span>
            <Switch checked={gen} onCheckedChange={setGen} />
          </label>
          <Field label="Model judge (optional)" hint="Model-judged faithfulness and relevance are reported separately and labelled as model-judged.">
            <NativeSelect value={judge} onChange={(e) => setJudge(e.target.value)} disabled={!gen || judges.length === 0}>
              <option value="">{judges.length ? "No judge" : "No judge provider configured"}</option>
              {judges.map(([m]) => <option key={m} value={m}>{m}</option>)}
            </NativeSelect>
          </Field>
          {run.error && <ErrorNote error={run.error} />}
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button onClick={() => run.mutate()} disabled={!ds || !pl || run.isPending} data-testid="start-run">{run.isPending && <Loader2 className="animate-spin" />} Start run</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function DatasetDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const router = useRouter();
  const file = useRef<HTMLInputElement>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const create = useMutation({
    mutationFn: () => api("/evaluations/datasets", { body: { name, description, cases: [] } }),
    onSuccess: (d: any) => { qc.invalidateQueries(); onOpenChange(false); router.push(`/evaluation/datasets/${d.id}`); },
  });
  const upload = useMutation({
    mutationFn: (f: File) => { const form = new FormData(); form.append("file", f); return api("/evaluations/datasets/upload", { method: "POST", form }); },
    onSuccess: (d: any) => { toast.success(`Imported ${d.case_count} cases`); qc.invalidateQueries(); onOpenChange(false); router.push(`/evaluation/datasets/${d.id}`); },
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>New evaluation dataset</DialogTitle>
          <DialogDescription>Create an empty dataset and add cases by hand, or import JSON / CSV.</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <Field label="Name"><Input value={name} onChange={(e) => setName(e.target.value)} /></Field>
          <Field label="Description"><Input value={description} onChange={(e) => setDescription(e.target.value)} /></Field>
          <Button className="w-full" disabled={!name.trim() || create.isPending} onClick={() => create.mutate()}>Create empty dataset</Button>
          <div className="flex items-center gap-3 py-1"><div className="h-px flex-1 bg-line" /><span className="eyebrow">or import</span><div className="h-px flex-1 bg-line" /></div>
          <Notice tone="neutral">
            <div><strong>CSV columns:</strong> <span className="font-mono text-[11.5px]">question, reference_answer, relevant_document_ids, evidence, category, expected_behavior, access_role</span>.
              Separate multiple documents or evidence with <span className="font-mono">|</span>. Documents can be referenced by ID or exact title.</div>
            <div className="mt-1"><strong>JSON:</strong> <span className="font-mono text-[11.5px]">{"{name, description, cases: [{question, relevant_documents: [{document_id, grade}], …}]}"}</span></div>
          </Notice>
          <input ref={file} type="file" accept=".json,.csv" className="hidden" data-testid="dataset-file" onChange={(e) => e.target.files?.[0] && upload.mutate(e.target.files[0])} />
          <Button variant="outline" className="w-full" disabled={upload.isPending} onClick={() => file.current?.click()}>{upload.isPending && <Loader2 className="animate-spin" />} Import JSON or CSV…</Button>
          {(create.error || upload.error) && <ErrorNote error={create.error || upload.error} />}
        </div>
      </DialogContent>
    </Dialog>
  );
}
