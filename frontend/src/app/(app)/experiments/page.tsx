"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FlaskConical, Loader2, Plus, X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { EmptyState, ErrorNote, Field, Loading, NativeSelect, PageHeader, StatusBadge, Tag } from "@/components/nexus/ui";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { atLeast, fmtScore, timeAgo } from "@/lib/format";
import { useSession, wsKey } from "@/lib/session";

const LABELS = "ABCDEF";

function NewExperiment({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const router = useRouter();
  const qc = useQueryClient();
  const { role } = useSession();
  const datasets = useQuery({ queryKey: wsKey("datasets"), queryFn: () => api("/evaluations/datasets"), enabled: open });
  const pipelines = useQuery({ queryKey: wsKey("pipelines"), queryFn: () => api("/pipelines"), enabled: open });
  const [name, setName] = useState("");
  const [hypothesis, setHypothesis] = useState("");
  const [ds, setDs] = useState("");
  const [arms, setArms] = useState<string[]>(["", ""]);
  const [asRole, setAsRole] = useState(role);
  useEffect(() => { if (!ds && datasets.data?.data?.[0]) setDs(datasets.data.data[0].id); }, [datasets.data, ds]);
  const create = useMutation({
    mutationFn: () => api("/experiments", { body: { name, hypothesis, dataset_id: ds, run_as_role: asRole, arms: arms.map((p, i) => ({ label: LABELS[i], pipeline_id: p })) } }),
    onSuccess: (e: any) => { toast.success("Experiment started"); qc.invalidateQueries(); onOpenChange(false); router.push(`/experiments/${e.id}`); },
  });
  const usable = (pipelines.data?.data ?? []).filter((p: any) => p.usable);
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>New experiment</DialogTitle>
          <DialogDescription>Run the same dataset through 2–6 pipelines and compare them on identical questions.</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <Field label="Question you want answered"><Input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Does a 200-token chunk size beat 400?" /></Field>
          <Field label="Hypothesis"><Textarea rows={2} value={hypothesis} onChange={(e) => setHypothesis(e.target.value)} placeholder="What you expect and why" /></Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Dataset"><NativeSelect value={ds} onChange={(e) => setDs(e.target.value)}>{datasets.data?.data?.map((d: any) => <option key={d.id} value={d.id}>{d.name}</option>)}</NativeSelect></Field>
            <Field label="Run as role"><NativeSelect value={asRole} onChange={(e) => setAsRole(e.target.value)}>
              {["owner", "admin", "member", "viewer"].filter((r) => atLeast(role, r)).map((r) => <option key={r}>{r}</option>)}</NativeSelect></Field>
          </div>
          <div className="space-y-1.5">
            <div className="text-[12px] font-medium text-ink-2">Arms</div>
            {arms.map((a, i) => (
              <div key={i} className="flex items-center gap-2">
                <Tag tone="teal">{LABELS[i]}</Tag>
                <NativeSelect className="flex-1" value={a} onChange={(e) => setArms(arms.map((x, j) => (j === i ? e.target.value : x)))}>
                  <option value="">Choose pipeline…</option>
                  {usable.map((p: any) => <option key={p.id} value={p.id}>{p.name} · v{p.current_version}</option>)}
                </NativeSelect>
                {arms.length > 2 && <button aria-label="Remove arm" onClick={() => setArms(arms.filter((_, j) => j !== i))} className="text-ink-3 hover:text-danger"><X className="size-4" /></button>}
              </div>
            ))}
            {arms.length < 6 && <Button variant="ghost" size="sm" onClick={() => setArms([...arms, ""])}><Plus /> Add arm</Button>}
          </div>
          {create.error && <ErrorNote error={create.error} />}
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button disabled={!name.trim() || !ds || arms.some((a) => !a) || create.isPending} onClick={() => create.mutate()}>{create.isPending && <Loader2 className="animate-spin" />} Start experiment</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function ExperimentsPage() {
  const { can } = useSession();
  const [open, setOpen] = useState(false);
  const exps = useQuery({ queryKey: wsKey("experiments"), queryFn: () => api("/experiments"),
    refetchInterval: (q) => (q.state.data?.data?.some((e: any) => e.status === "running") ? 3000 : false) });
  return (
    <div className="space-y-6">
      <PageHeader title="Experiments" description="Controlled comparisons: every arm answers the same labelled questions, so differences come from the pipeline, not the sample."
        actions={can("member") && <Button size="sm" onClick={() => setOpen(true)}><Plus /> New experiment</Button>} />
      {exps.isPending ? <Loading /> : exps.error ? <ErrorNote error={exps.error} /> : exps.data.data.length === 0 ? (
        <EmptyState icon={FlaskConical} title="No experiments yet" description="Compare dense-only, hybrid and reranked pipelines on the same dataset." />
      ) : (
        <div className="space-y-3">
          {exps.data.data.map((e: any) => {
            const best = [...(e.runs ?? [])].filter((r: any) => r.metrics).sort((a: any, b: any) => b.metrics.retrieval["mrr@10"] - a.metrics.retrieval["mrr@10"])[0];
            return (
              <Link key={e.id} href={`/experiments/${e.id}`} className="group block rounded-lg border border-line bg-panel p-4 hover:border-line-strong">
                <div className="flex flex-wrap items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="font-heading text-[15px] font-semibold text-ink group-hover:text-teal">{e.name}</div>
                    <p className="mt-1 line-clamp-2 text-[12.5px] text-ink-2">{e.hypothesis}</p>
                  </div>
                  <StatusBadge status={e.status} />
                </div>
                {e.status === "running" && <Progress className="mt-3" value={(e.progress.completed / Math.max(1, e.progress.total)) * 100} />}
                <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-line pt-2.5 text-[11.5px] text-ink-3">
                  {e.runs?.map((r: any) => <Tag key={r.id}>{r.arm_label} · {r.pipeline_name}</Tag>)}
                  {best && <span className="ml-auto">Best MRR@10: <span className="text-ink">arm {best.arm_label}</span> <span className="font-mono text-teal">{fmtScore(best.metrics.retrieval["mrr@10"])}</span></span>}
                  <span className={best ? "" : "ml-auto"}>· {e.dataset_name} · {timeAgo(e.created_at)}</span>
                </div>
              </Link>
            );
          })}
        </div>
      )}
      <NewExperiment open={open} onOpenChange={setOpen} />
    </div>
  );
}
