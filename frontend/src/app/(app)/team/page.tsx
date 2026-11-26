"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Minus, UserPlus, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { ErrorNote, Loading, NativeSelect, Notice, PageHeader, Panel, Tag } from "@/components/nexus/ui";
import { Avatar } from "@/components/shell/sidebar";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { ACTION_LABEL, atLeast, fmtDate, timeAgo } from "@/lib/format";
import { useSession, wsKey } from "@/lib/session";

const MATRIX: [string, string][] = [
  ["Search and read permitted documents", "viewer"], ["View evaluations, experiments and traces", "viewer"],
  ["Upload documents, add sources", "member"], ["Create pipelines, datasets, runs, experiments", "member"],
  ["Build indexes, set default pipeline", "admin"], ["Delete documents and sources", "admin"],
  ["Manage members and document permissions", "admin"], ["Read every restricted document", "admin"], ["Manage owners, delete workspace", "owner"],
];

export default function TeamPage() {
  const { can, role, me } = useSession();
  const qc = useQueryClient();
  const [email, setEmail] = useState("");
  const [newRole, setNewRole] = useState("member");
  const members = useQuery({ queryKey: wsKey("members"), queryFn: () => api("/workspaces/members") });
  const audit = useQuery({ queryKey: wsKey("audit"), queryFn: () => api("/workspaces/audit?limit=200"), enabled: can("admin") });
  const roles = ["owner", "admin", "member", "viewer"].filter((r) => atLeast(role, r));
  const ok = (msg: string) => () => { toast.success(msg); qc.invalidateQueries({ queryKey: wsKey("members") }); qc.invalidateQueries({ queryKey: wsKey("audit") }); };
  const add = useMutation({ mutationFn: () => api("/workspaces/members", { body: { email, role: newRole } }), onSuccess: () => { setEmail(""); ok("Member added")(); } });
  const change = useMutation({ mutationFn: ({ id, r }: { id: string; r: string }) => api(`/workspaces/members/${id}`, { method: "PATCH", body: { role: r } }),
    onSuccess: ok("Role updated"), onError: (e) => toast.error(e.message) });
  const remove = useMutation({ mutationFn: (id: string) => api(`/workspaces/members/${id}`, { method: "DELETE" }), onSuccess: ok("Member removed"), onError: (e) => toast.error(e.message) });

  return (
    <div className="space-y-6">
      <PageHeader title="Team & Access" description="Roles are enforced by the API on every request, and document permissions are enforced inside the retrieval query. The UI only reflects them." />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_420px]">
        <Panel title="Members" bodyClassName="p-0">
          {can("admin") && (
            <div className="flex flex-wrap gap-2 border-b border-line p-3">
              <Input className="h-8 min-w-[220px] flex-1" type="email" placeholder="Email of a registered user" value={email} onChange={(e) => setEmail(e.target.value)} />
              <NativeSelect value={newRole} onChange={(e) => setNewRole(e.target.value)}>{roles.map((r) => <option key={r}>{r}</option>)}</NativeSelect>
              <Button size="sm" className="h-8" disabled={!email.includes("@") || add.isPending} onClick={() => add.mutate()}><UserPlus /> Add member</Button>
              {add.error && <ErrorNote className="w-full" error={add.error} />}
            </div>
          )}
          {members.isPending ? <Loading className="px-4" /> : (
            <ul className="divide-y divide-line">
              {members.data?.map((m: any) => (
                <li key={m.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                  <Avatar name={m.name} className="size-8" />
                  <div className="min-w-0 flex-1">
                    <div className="text-[13.5px] text-ink">{m.name} {m.is_you && <span className="text-[11.5px] text-ink-3">(you)</span>}</div>
                    <div className="text-[12px] text-ink-3">{m.email} · last sign-in {m.last_login_at ? timeAgo(m.last_login_at) : "never"}</div>
                  </div>
                  {can("admin") && !m.is_you && atLeast(role, m.role) ? (
                    <>
                      <NativeSelect aria-label={`Role for ${m.name}`} value={m.role} onChange={(e) => change.mutate({ id: m.id, r: e.target.value })}>
                        {roles.map((r) => <option key={r}>{r}</option>)}
                      </NativeSelect>
                      <Button variant="ghost" size="icon-sm" aria-label={`Remove ${m.name}`} onClick={() => remove.mutate(m.id)}><X /></Button>
                    </>
                  ) : <Tag tone={m.role === "owner" ? "teal" : m.role === "admin" ? "blue" : "neutral"}>{m.role}</Tag>}
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel title="What each role can do" bodyClassName="p-0">
          <table className="w-full text-[12.5px]">
            <thead><tr className="border-b border-line text-[11px] text-ink-3"><th className="py-2 pl-4 text-left font-medium">Capability</th>
              {["viewer", "member", "admin", "owner"].map((r) => <th key={r} className="px-2 py-2 font-medium capitalize">{r}</th>)}</tr></thead>
            <tbody>{MATRIX.map(([cap, min]) => (
              <tr key={cap} className="border-b border-line last:border-0">
                <td className="py-1.5 pl-4 text-ink-2">{cap}</td>
                {["viewer", "member", "admin", "owner"].map((r) => (
                  <td key={r} className="px-2 py-1.5 text-center">{atLeast(r, min) ? <Check className="mx-auto size-3.5 text-teal" aria-label="yes" /> : <Minus className="mx-auto size-3.5 text-ink-3" aria-label="no" />}</td>
                ))}
              </tr>
            ))}</tbody>
          </table>
          <p className="px-4 py-2.5 text-[11.5px] text-ink-3">Restricted documents are also readable by individual users or roles granted access on the document. You are signed in as <strong className="text-ink-2">{me.name}</strong> ({role}).</p>
        </Panel>
      </div>
      <Panel id="audit" title="Audit log" subtitle="Security-relevant actions in this workspace" bodyClassName="p-0">
        {!can("admin") ? <Notice className="m-4" tone="neutral">The audit log is visible to admins and owners.</Notice> : audit.isPending ? <Loading className="px-4" /> : (
          <div className="scroll-thin max-h-[480px] overflow-auto">
            <table className="w-full min-w-[640px] text-[12.5px]">
              <thead className="sticky top-0 bg-panel"><tr className="border-b border-line text-left text-[11px] text-ink-3"><th className="py-2 pl-4 font-medium">When</th>
                <th className="px-3 py-2 font-medium">Actor</th><th className="px-3 py-2 font-medium">Action</th><th className="py-2 pr-4 font-medium">Details</th></tr></thead>
              <tbody>{audit.data?.map((e: any) => (
                <tr key={e.id} className="border-b border-line last:border-0">
                  <td className="py-1.5 pl-4 whitespace-nowrap text-ink-2">{fmtDate(e.created_at)}</td>
                  <td className="px-3 py-1.5 text-ink">{e.actor ?? "System"}</td>
                  <td className="px-3 py-1.5"><span className="text-ink-2">{ACTION_LABEL[e.action] ?? e.action}</span> <span className="font-mono text-[10.5px] text-ink-3">{e.action}</span></td>
                  <td className="max-w-[360px] truncate py-1.5 pr-4 font-mono text-[11px] text-ink-3" title={JSON.stringify(e.details)}>{e.details ? JSON.stringify(e.details) : ""}</td>
                </tr>
              ))}</tbody>
            </table>
            {audit.data?.length === 0 && <p className="p-4 text-[13px] text-ink-2">No events yet.</p>}
          </div>
        )}
      </Panel>
    </div>
  );
}
