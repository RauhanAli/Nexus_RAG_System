"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, CircleDashed } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { ConfirmButton } from "@/components/nexus/confirm";
import { ErrorNote, KV, Loading, Mono, Notice, PageHeader, Panel, Tag } from "@/components/nexus/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { useSession, wsKey } from "@/lib/session";

export default function SettingsPage() {
  const { can, workspace } = useSession();
  const qc = useQueryClient();
  const s = useQuery({ queryKey: wsKey("settings"), queryFn: () => api("/settings") });
  const ws = useQuery({ queryKey: wsKey("workspace"), queryFn: () => api("/workspaces/current") });
  const [name, setName] = useState("");
  useEffect(() => { if (ws.data) setName(ws.data.name); }, [ws.data]);
  const rename = useMutation({ mutationFn: () => api("/workspaces/current", { method: "PATCH", body: { name } }),
    onSuccess: () => { toast.success("Workspace renamed"); qc.invalidateQueries(); } });

  if (s.isPending) return <Loading />;
  if (s.error) return <ErrorNote error={s.error} />;
  const d = s.data;
  return (
    <div className="space-y-6">
      <PageHeader title="Settings" description="Workspace details and the model providers available to pipelines. Provider keys are read from server environment variables and are never sent to the browser." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Workspace">
          <div className="space-y-3">
            <div className="flex gap-2">
              <Input value={name} onChange={(e) => setName(e.target.value)} disabled={!can("admin")} aria-label="Workspace name" />
              {can("admin") && <Button onClick={() => rename.mutate()} disabled={!name.trim() || name === ws.data?.name || rename.isPending}>Rename</Button>}
            </div>
            <KV items={[["Slug", <Mono key="s">{ws.data?.slug}</Mono>], ["Your role", <Tag key="r">{workspace.role}</Tag>], ["Created", fmtDate(ws.data?.created_at)],
              ["Demo workspace", workspace.is_demo ? "yes — contains fictional sample data" : "no"]]} />
          </div>
        </Panel>
        <Panel title="Runtime">
          <KV items={[["Environment", d.environment], ["Task execution", <Mono key="t">{d.task_mode}</Mono>], ["Max upload", `${d.max_upload_mb} MB per file`],
            ["OTLP trace export", d.otlp_export ? "enabled" : "disabled (spans stored in PostgreSQL only)"], ["Demo mode", d.demo_mode ? "on" : "off"]]} />
        </Panel>
      </div>
      <Panel title="Model providers" subtitle="Unconfigured providers are shown but cannot be selected in pipelines" bodyClassName="p-0">
        <ul className="divide-y divide-line">
          {Object.entries(d.providers).map(([k, p]: [string, any]) => (
            <li key={k} className="flex flex-wrap items-center gap-3 px-4 py-3">
              {p.configured ? <CheckCircle2 className="size-4 text-teal" /> : <CircleDashed className="size-4 text-ink-3" />}
              <span className="w-28 font-medium text-ink">{k}</span>
              <span className="flex gap-1">{p.kind.map((x: string) => <Tag key={x}>{x}</Tag>)}</span>
              <span className="ml-auto text-[12.5px] text-ink-2">{p.configured ? p.detail : <>Not configured — {p.detail}</>}</span>
            </li>
          ))}
        </ul>
      </Panel>
      {can("owner") && (
        <Panel title="Danger zone">
          {workspace.is_demo ? <Notice tone="neutral">The demo workspace cannot be deleted from the UI. Reset it with <span className="font-mono">python -m app.seed.seed --reset</span>.</Notice> : (
            <ConfirmButton variant="destructive" title={`Delete “${workspace.name}”?`} confirmLabel="Delete workspace"
              description="Permanently deletes every document, index, pipeline, evaluation and trace in this workspace. This cannot be undone."
              onConfirm={async () => { await api("/workspaces/current", { method: "DELETE" }); window.localStorage.removeItem("nexus.workspace"); window.location.href = "/overview"; }}>Delete workspace</ConfirmButton>
          )}
        </Panel>
      )}
    </div>
  );
}
