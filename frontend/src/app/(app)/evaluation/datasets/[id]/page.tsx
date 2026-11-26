"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Lock, Play, Plus, Trash2, X } from "lucide-react";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { ConfirmButton } from "@/components/nexus/confirm";
import { CATEGORY_LABEL, NewRunDialog } from "@/components/nexus/eval-bits";
import { ErrorNote, Field, Loading, NativeSelect, PageHeader, Panel, Tag } from "@/components/nexus/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useSession, wsKey } from "@/lib/session";

const BLANK = { question: "", reference_answer: "", category: "semantic", expected_behavior: "answer", access_role: "", evidence: "", relevant: [] as { document_id: string; title: string; grade: number }[] };

function AddCase({ dsid }: { dsid: string }) {
  const qc = useQueryClient();
  const [c, setC] = useState(BLANK);
  const [pick, setPick] = useState("");
  const docs = useQuery({ queryKey: wsKey("documents", "all-indexed"), queryFn: () => api("/documents?status=indexed&page_size=200&sort=title") });
  const add = useMutation({
    mutationFn: () => api(`/evaluations/datasets/${dsid}/cases`, { body: {
      question: c.question, reference_answer: c.reference_answer, category: c.category, expected_behavior: c.expected_behavior,
      access_role: c.access_role || null, evidence: c.evidence.split("\n").map((s) => s.trim()).filter(Boolean),
      relevant_documents: c.relevant.map((r) => ({ document_id: r.document_id, grade: r.grade })) } }),
    onSuccess: () => { toast.success("Case added"); setC(BLANK); qc.invalidateQueries({ queryKey: wsKey("dataset", dsid) }); qc.invalidateQueries({ queryKey: wsKey("datasets") }); },
  });
  return (
    <Panel title="Add a case" subtitle="Label which documents answer the question. Grade 3 = authoritative, 2 = supporting, 1 = related.">
      <div className="space-y-3">
        <Field label="Question"><Input value={c.question} onChange={(e) => setC({ ...c, question: e.target.value })} placeholder="What a real user would ask" /></Field>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Category"><NativeSelect value={c.category} onChange={(e) => setC({ ...c, category: e.target.value })}>
            {Object.entries(CATEGORY_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</NativeSelect></Field>
          <Field label="Expected behaviour"><NativeSelect value={c.expected_behavior} onChange={(e) => setC({ ...c, expected_behavior: e.target.value })}>
            <option value="answer">Answer</option><option value="abstain">Abstain</option></NativeSelect></Field>
          <Field label="Answerable from role" hint="For permission cases"><NativeSelect value={c.access_role} onChange={(e) => setC({ ...c, access_role: e.target.value })}>
            <option value="">Any role</option>{["viewer", "member", "admin", "owner"].map((r) => <option key={r}>{r}</option>)}</NativeSelect></Field>
        </div>
        <Field label="Reference answer"><Textarea rows={2} value={c.reference_answer} onChange={(e) => setC({ ...c, reference_answer: e.target.value })} /></Field>
        <Field label="Relevant documents">
          <div className="space-y-1.5">
            {c.relevant.map((r, i) => (
              <div key={r.document_id} className="flex items-center gap-2 rounded border border-line px-2 py-1 text-[12.5px]">
                <span className="min-w-0 flex-1 truncate">{r.title}</span>
                <NativeSelect className="h-7" value={r.grade} onChange={(e) => setC({ ...c, relevant: c.relevant.map((x, j) => j === i ? { ...x, grade: Number(e.target.value) } : x) })}>
                  <option value={3}>grade 3</option><option value={2}>grade 2</option><option value={1}>grade 1</option></NativeSelect>
                <button aria-label="Remove" onClick={() => setC({ ...c, relevant: c.relevant.filter((_, j) => j !== i) })} className="text-ink-3 hover:text-danger"><X className="size-3.5" /></button>
              </div>
            ))}
            <div className="flex gap-2">
              <NativeSelect className="flex-1" value={pick} onChange={(e) => setPick(e.target.value)}>
                <option value="">Choose a document…</option>
                {docs.data?.data?.filter((d: any) => !c.relevant.some((r) => r.document_id === d.id)).map((d: any) => <option key={d.id} value={d.id}>{d.title}</option>)}
              </NativeSelect>
              <Button variant="outline" size="sm" disabled={!pick} onClick={() => { const d = docs.data.data.find((x: any) => x.id === pick); setC({ ...c, relevant: [...c.relevant, { document_id: d.id, title: d.title, grade: 3 }] }); setPick(""); }}><Plus /> Add</Button>
            </div>
          </div>
        </Field>
        <Field label="Evidence sentences (one per line, verbatim)"><Textarea rows={2} value={c.evidence} onChange={(e) => setC({ ...c, evidence: e.target.value })} /></Field>
        {add.error && <ErrorNote error={add.error} />}
        <Button size="sm" disabled={c.question.trim().length < 3 || add.isPending} onClick={() => add.mutate()}><Plus /> Add case</Button>
      </div>
    </Panel>
  );
}

export default function DatasetPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const { can } = useSession();
  const [runOpen, setRunOpen] = useState(false);
  const [cat, setCat] = useState("");
  const ds = useQuery({ queryKey: wsKey("dataset", id), queryFn: () => api(`/evaluations/datasets/${id}`) });
  if (ds.isPending) return <Loading />;
  if (ds.error) return <ErrorNote error={ds.error} />;
  const d = ds.data;
  const cases = d.cases.filter((c: any) => !cat || c.category === cat);
  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Evaluation dataset" title={d.name} description={d.description}
        actions={<>
          {d.is_demo && <Tag tone="amber">DEMO DATA</Tag>}
          {can("member") && <Button size="sm" onClick={() => setRunOpen(true)} disabled={!d.cases.length}><Play /> Run evaluation</Button>}
          {can("member") && <ConfirmButton size="sm" variant="ghost" title="Delete dataset?" confirmLabel="Delete" description="Deletes the dataset, its cases and every evaluation run that used it."
            onConfirm={async () => { await api(`/evaluations/datasets/${id}`, { method: "DELETE" }); qc.invalidateQueries(); router.push("/evaluation"); }}><Trash2 /> Delete</ConfirmButton>}
        </>} />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_420px]">
        <Panel title={`${d.cases.length} cases`} bodyClassName="p-0" actions={
          <NativeSelect aria-label="Category" value={cat} onChange={(e) => setCat(e.target.value)}><option value="">All categories</option>
            {Object.entries(CATEGORY_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</NativeSelect>}>
          <ul className="divide-y divide-line">
            {cases.map((c: any) => (
              <li key={c.id} className="group px-4 py-3">
                <div className="flex items-start gap-2">
                  <div className="min-w-0 flex-1">
                    <div className="text-[13.5px] text-ink">{c.question}</div>
                    <div className="mt-1 flex flex-wrap items-center gap-1">
                      <Tag>{CATEGORY_LABEL[c.category] ?? c.category}</Tag>
                      {c.expected_behavior === "abstain" && <Tag tone="amber">expects abstention</Tag>}
                      {c.access_role && <Tag tone="blue"><Lock className="size-3" /> {c.access_role}+</Tag>}
                      {c.relevant_documents.map((r: any) => <Tag key={r.document_id} tone={r.grade === 3 ? "teal" : "neutral"}>{r.restricted ? "restricted doc" : r.title} · g{r.grade}</Tag>)}
                    </div>
                    {c.reference_answer && <p className={`mt-1.5 text-[12.5px] ${c.redacted ? "italic text-ink-3" : "text-ink-2"}`}>{c.reference_answer}</p>}
                    {c.notes && <p className="mt-1 text-[11.5px] text-ink-3">Note: {c.notes}</p>}
                  </div>
                  {can("member") && (
                    <button aria-label="Delete case" className="text-ink-3 opacity-0 group-hover:opacity-100 hover:text-danger focus:opacity-100"
                      onClick={async () => { await api(`/evaluations/datasets/${id}/cases/${c.id}`, { method: "DELETE" }); qc.invalidateQueries({ queryKey: wsKey("dataset", id) }); }}>
                      <Trash2 className="size-3.5" /></button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </Panel>
        {can("member") && <div><AddCase dsid={id} /></div>}
      </div>
      <NewRunDialog open={runOpen} onOpenChange={setRunOpen} datasetId={id} />
    </div>
  );
}
