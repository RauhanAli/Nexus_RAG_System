"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileUp, RefreshCw, RotateCcw, Trash2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { DocumentsTable, Pager } from "@/components/nexus/documents-table";
import { ConfirmButton } from "@/components/nexus/confirm";
import { UploadDialog } from "@/components/nexus/upload-dialog";
import { EmptyState, ErrorNote, KV, Loading, Mono, Notice, PageHeader, Panel, Stat, StatusBadge } from "@/components/nexus/ui";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { fmtDate, fmtNum, shortId, timeAgo } from "@/lib/format";
import { useSession, wsKey } from "@/lib/session";

export default function SourcePage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const { can } = useSession();
  const [page, setPage] = useState(1);
  const [uploading, setUploading] = useState(false);
  const source = useQuery({ queryKey: wsKey("source", id), queryFn: () => api(`/sources/${id}`), refetchInterval: (q) => (q.state.data?.processing_count ? 2500 : false) });
  const docs = useQuery({ queryKey: wsKey("documents", { source_id: id, page }), queryFn: () => api(`/documents?source_id=${id}&page=${page}&page_size=25`),
    refetchInterval: source.data?.processing_count ? 2500 : false });
  const history = useQuery({ queryKey: wsKey("source-history", id), queryFn: () => api(`/sources/${id}/history`) });
  const done = (msg: string) => () => { toast.success(msg); qc.invalidateQueries(); };
  const sync = useMutation({ mutationFn: () => api(`/sources/${id}/sync`, { method: "POST" }),
    onSuccess: (r: any) => { toast.success(r.changed ? "Content changed — re-indexing" : "No changes since last sync"); qc.invalidateQueries(); }, onError: (e) => toast.error(e.message) });
  const retry = useMutation({ mutationFn: () => api(`/sources/${id}/retry-failed`, { method: "POST" }), onSuccess: done("Retrying failed documents"), onError: (e) => toast.error(e.message) });
  const del = useMutation({ mutationFn: () => api(`/sources/${id}`, { method: "DELETE" }),
    onSuccess: () => { toast.success("Source deleted"); qc.invalidateQueries(); router.push("/sources"); }, onError: (e) => toast.error(e.message) });

  if (source.isPending) return <Loading />;
  if (source.error) return <ErrorNote error={source.error} />;
  const s = source.data;
  return (
    <div className="space-y-6">
      <PageHeader eyebrow={s.connector?.label ?? s.source_type} title={s.name}
        description={s.config?.url ? <a href={s.config.url} className="font-mono text-[12.5px] text-teal hover:underline" target="_blank" rel="noreferrer noopener">{s.config.url}</a> : undefined}
        actions={can("member") && s.status !== "unconfigured" && (
          <>
            {s.source_type === "upload" && <Button size="sm" onClick={() => setUploading(true)}><FileUp /> Upload</Button>}
            {s.source_type === "url" && <Button size="sm" variant="outline" disabled={sync.isPending} onClick={() => sync.mutate()}><RefreshCw className={sync.isPending ? "animate-spin" : ""} /> Sync now</Button>}
            {s.failed_count > 0 && <Button size="sm" variant="outline" onClick={() => retry.mutate()}><RotateCcw /> Retry {s.failed_count} failed</Button>}
            {can("admin") && <ConfirmButton size="sm" variant="destructive" title={`Delete “${s.name}”?`} confirmLabel="Delete source"
              description={`This permanently deletes the source, its ${s.document_count} documents, their chunks and embeddings. This cannot be undone.`}
              onConfirm={() => del.mutateAsync()}><Trash2 /> Delete</ConfirmButton>}
          </>
        )} />
      {s.status === "unconfigured" && <Notice>{s.last_error} The source is listed so the connector framework is visible, but it has no credentials and ingests nothing.</Notice>}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Documents" value={fmtNum(s.document_count)} />
        <Stat label="Chunks (default index)" value={fmtNum(s.chunk_count)} />
        <Stat label="Processing" value={fmtNum(s.processing_count)} />
        <Stat label="Failed" value={fmtNum(s.failed_count)} tone={s.failed_count ? "danger" : undefined} />
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Panel title="Documents" bodyClassName="pt-1">
          {docs.isPending ? <Loading /> : docs.data.data.length === 0 ? (
            <EmptyState className="my-3" title="No documents in this source" description={s.source_type === "upload" ? "Upload files to add them here." : undefined} />
          ) : (
            <>
              <DocumentsTable rows={docs.data.data} showSource={false} />
              <Pager meta={docs.data.meta} onPage={setPage} />
            </>
          )}
        </Panel>
        <div className="space-y-4">
          <Panel title="Details">
            <KV items={[["Status", <StatusBadge key="s" status={s.status} />], ["Type", s.source_type], ["Created", fmtDate(s.created_at)],
              ["Last synced", s.last_synced_at ? fmtDate(s.last_synced_at) : "—"], ["Formats", (s.connector?.formats ?? []).join(", ") || "—"], ["Source ID", <Mono key="i">{shortId(s.id)}</Mono>]]} />
          </Panel>
          <Panel title="Sync & ingestion history" bodyClassName="p-0">
            {history.data?.data?.length ? (
              <ul className="scroll-thin max-h-[420px] divide-y divide-line overflow-y-auto">
                {history.data.data.map((j: any) => (
                  <li key={j.id} className="px-4 py-2.5 text-[12.5px]">
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-ink">{j.document_title ?? j.kind}</span>
                      <StatusBadge status={j.status} />
                    </div>
                    <div className="mt-0.5 flex items-center gap-2 text-[11px] text-ink-3">
                      <span>{j.kind} · attempt {j.attempt}</span><span>·</span><span>{timeAgo(j.created_at)}</span>
                      {j.trace_id && <Link className="ml-auto font-mono text-ink-2 hover:text-teal" href={`/observability/traces/${j.trace_id}`}>trace {j.trace_id.slice(0, 8)}</Link>}
                    </div>
                    {j.error && <div className="mt-1 text-[11.5px] text-danger">{j.error}</div>}
                  </li>
                ))}
              </ul>
            ) : <p className="p-4 text-[13px] text-ink-2">No ingestion history.</p>}
          </Panel>
        </div>
      </div>
      <UploadDialog open={uploading} onOpenChange={setUploading} sourceId={id} />
    </div>
  );
}
