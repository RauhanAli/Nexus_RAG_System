"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Cloud, FileUp, Globe, Loader2, Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { UploadDialog } from "@/components/nexus/upload-dialog";
import { EmptyState, ErrorNote, Field, Loading, NativeSelect, Notice, PageHeader, StatusBadge, Tag } from "@/components/nexus/ui";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { fmtNum, timeAgo } from "@/lib/format";
import { useSession, wsKey } from "@/lib/session";

const SOURCE_ICON: Record<string, any> = { upload: FileUp, url: Globe };

function AddSourceDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const connectors = useQuery({ queryKey: wsKey("connectors"), queryFn: () => api("/sources/connectors"), enabled: open });
  const [type, setType] = useState("url");
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [visibility, setVisibility] = useState("workspace");
  const create = useMutation({
    mutationFn: () => api("/sources", { body: { name, source_type: type, url: type === "url" ? url : undefined, visibility } }),
    onSuccess: (s: any) => {
      toast.success(s.status === "unconfigured" ? "Source recorded as not configured" : type === "url" ? "Page fetched — ingestion started" : "Source created");
      qc.invalidateQueries();
      onOpenChange(false);
      setName(""); setUrl("");
    },
  });
  const selected = connectors.data?.find((c: any) => c.type === type);
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Add knowledge source</DialogTitle>
          <DialogDescription>Sources group documents and define how they arrive. Uploads and public web pages work today; SaaS connectors are not implemented in this build.</DialogDescription>
        </DialogHeader>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {(connectors.data ?? []).map((c: any) => (
            <button key={c.type} onClick={() => setType(c.type)}
              className={`rounded-md border px-3 py-2 text-left text-[12.5px] ${type === c.type ? "border-teal bg-teal/10" : "border-line hover:border-line-strong"}`}>
              <div className="font-medium text-ink">{c.label}</div>
              <div className="mt-0.5 text-[11px] text-ink-3">{c.status === "available" ? "Available" : "Not configured"}</div>
            </button>
          ))}
        </div>
        <div className="space-y-3">
          <Field label="Name"><Input value={name} onChange={(e) => setName(e.target.value)} placeholder={type === "url" ? "e.g. Public status page" : "e.g. HR policies"} /></Field>
          {type === "url" && (
            <Field label="URL" hint="Fetched server-side; private and internal network addresses are refused.">
              <Input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…" type="url" />
            </Field>
          )}
          {(type === "url" || type === "upload") && (
            <Field label="Visibility">
              <NativeSelect value={visibility} onChange={(e) => setVisibility(e.target.value)}>
                <option value="workspace">Workspace</option><option value="restricted">Restricted</option>
              </NativeSelect>
            </Field>
          )}
          {selected && selected.status !== "available" && (
            <Notice>{selected.label} sync is not implemented in this build. The source will be saved as <strong>not configured</strong> so it is visible, but nothing will be ingested.</Notice>
          )}
          {create.error && <ErrorNote error={create.error} />}
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button disabled={!name.trim() || (type === "url" && !url) || create.isPending} onClick={() => create.mutate()}>
            {create.isPending && <Loader2 className="animate-spin" />} {type === "url" ? "Fetch and ingest" : "Create source"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function SourcesPage() {
  const { can } = useSession();
  const [adding, setAdding] = useState(false);
  const [uploading, setUploading] = useState(false);
  const { data, isPending, error } = useQuery({ queryKey: wsKey("sources"), queryFn: () => api("/sources"), refetchInterval: (q) =>
    q.state.data?.data?.some((s: any) => s.processing_count > 0) ? 3000 : false });

  return (
    <div className="space-y-6">
      <PageHeader title="Knowledge Sources" description="Where documents come from. Each source tracks its documents, chunk counts, sync state and failures."
        actions={can("member") && (
          <>
            <Button variant="outline" size="sm" onClick={() => setUploading(true)}><FileUp /> Upload files</Button>
            <Button size="sm" onClick={() => setAdding(true)}><Plus /> Add source</Button>
          </>
        )} />
      {isPending ? <Loading /> : error ? <ErrorNote error={error} /> : data.data.length === 0 ? (
        <EmptyState icon={Cloud} title="No sources yet" description="Upload files or add a web page to start building your knowledge base." />
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {data.data.map((s: any) => {
            const Icon = SOURCE_ICON[s.source_type] ?? Cloud;
            return (
              <Link key={s.id} href={`/sources/${s.id}`} className="group flex flex-col rounded-lg border border-line bg-panel p-4 transition-colors hover:border-line-strong">
                <div className="flex items-start gap-3">
                  <span className="grid size-9 shrink-0 place-items-center rounded-md border border-line bg-shell-2"><Icon className="size-4 text-ink-2" /></span>
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-heading text-[14px] font-semibold text-ink group-hover:text-teal">{s.name}</div>
                    <div className="mt-0.5 text-[12px] text-ink-2">{s.connector?.label ?? s.source_type}</div>
                  </div>
                  <StatusBadge status={s.processing_count > 0 ? "processing" : s.status} />
                </div>
                <dl className="mt-4 grid grid-cols-3 gap-2 border-t border-line pt-3">
                  {[["Documents", s.document_count], ["Chunks", s.chunk_count], ["Failed", s.failed_count]].map(([k, v]) => (
                    <div key={k as string}>
                      <dt className="text-[11px] text-ink-3">{k}</dt>
                      <dd className={`font-mono text-[15px] tabular ${k === "Failed" && (v as number) > 0 ? "text-danger" : "text-ink"}`}>{fmtNum(v as number)}</dd>
                    </div>
                  ))}
                </dl>
                <div className="mt-3 flex items-center justify-between text-[11.5px] text-ink-3">
                  <span>{s.status === "unconfigured" ? "Never synced" : s.last_synced_at ? `Synced ${timeAgo(s.last_synced_at)}` : `Created ${timeAgo(s.created_at)}`}</span>
                  {s.config?.url && <Tag className="max-w-[55%] truncate">{new URL(s.config.url).host}</Tag>}
                </div>
                {s.last_error && <p className="mt-2 line-clamp-2 text-[11.5px] text-ink-3">{s.last_error}</p>}
              </Link>
            );
          })}
        </div>
      )}
      <AddSourceDialog open={adding} onOpenChange={setAdding} />
      <UploadDialog open={uploading} onOpenChange={setUploading} sources={data?.data?.filter((s: any) => s.source_type === "upload")} />
    </div>
  );
}
