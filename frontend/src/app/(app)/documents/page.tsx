"use client";

import { useQuery } from "@tanstack/react-query";
import { FileUp, Library, Search } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { DocumentsTable, Pager } from "@/components/nexus/documents-table";
import { UploadDialog } from "@/components/nexus/upload-dialog";
import { EmptyState, ErrorNote, Loading, NativeSelect, PageHeader, Panel } from "@/components/nexus/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useSession, wsKey } from "@/lib/session";

const STATUSES = ["", "indexed", "processing", "queued", "failed"];
const TYPES = ["", "pdf", "docx", "md", "txt", "csv", "url"];

export default function DocumentsPage() {
  const { can } = useSession();
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const [q, setQ] = useState(params.get("q") ?? "");
  const [debounced, setDebounced] = useState(q);
  const status = params.get("status") ?? "";
  const type = params.get("type") ?? "";
  const source = params.get("source") ?? "";
  const visibility = params.get("visibility") ?? "";
  const sort = params.get("sort") ?? "-uploaded_at";
  const page = Number(params.get("page") ?? 1);
  const uploading = params.get("upload") === "1";

  useEffect(() => { const t = setTimeout(() => setDebounced(q), 250); return () => clearTimeout(t); }, [q]);

  function setParam(k: string, v: string | null) {
    const next = new URLSearchParams(params.toString());
    if (v) next.set(k, v); else next.delete(k);
    if (k !== "page") next.delete("page");
    router.replace(`${pathname}?${next.toString()}`, { scroll: false });
  }
  useEffect(() => { if (debounced !== (params.get("q") ?? "")) setParam("q", debounced || null); }, [debounced]);

  const qs = new URLSearchParams({ page: String(page), page_size: "25", sort });
  if (debounced) qs.set("q", debounced);
  if (status) qs.set("status", status);
  if (type) qs.set("source_type", type);
  if (source) qs.set("source_id", source);
  if (visibility) qs.set("visibility", visibility);
  const docs = useQuery({
    queryKey: wsKey("documents", qs.toString()),
    queryFn: () => api(`/documents?${qs}`),
    placeholderData: (prev) => prev,
    refetchInterval: (query) => (query.state.data?.data?.some((d: any) => ["queued", "processing"].includes(d.status)) ? 2500 : false),
  });
  const sources = useQuery({ queryKey: wsKey("sources"), queryFn: () => api("/sources") });
  const filtered = !!(debounced || status || type || source || visibility);

  return (
    <div className="space-y-6">
      <PageHeader title="Documents" description="Every document you can access in this workspace. Restricted documents are only listed for people allowed to retrieve them."
        actions={can("member") && <Button size="sm" onClick={() => setParam("upload", "1")}><FileUp /> Upload</Button>} />
      <Panel bodyClassName="p-0">
        <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
          <div className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-ink-3" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter by title or filename" className="h-8 pl-8" aria-label="Filter documents" />
          </div>
          <NativeSelect aria-label="Status" value={status} onChange={(e) => setParam("status", e.target.value)}>
            {STATUSES.map((s) => <option key={s} value={s}>{s ? s[0].toUpperCase() + s.slice(1) : "All statuses"}</option>)}
          </NativeSelect>
          <NativeSelect aria-label="Type" value={type} onChange={(e) => setParam("type", e.target.value)}>
            {TYPES.map((s) => <option key={s} value={s}>{s ? s.toUpperCase() : "All types"}</option>)}
          </NativeSelect>
          <NativeSelect aria-label="Source" value={source} onChange={(e) => setParam("source", e.target.value)} className="max-w-[200px]">
            <option value="">All sources</option>
            {sources.data?.data?.map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </NativeSelect>
          <NativeSelect aria-label="Visibility" value={visibility} onChange={(e) => setParam("visibility", e.target.value)}>
            <option value="">Any visibility</option><option value="workspace">Workspace</option><option value="restricted">Restricted</option>
          </NativeSelect>
          <NativeSelect aria-label="Sort" value={sort} onChange={(e) => setParam("sort", e.target.value)}>
            <option value="-uploaded_at">Newest</option><option value="uploaded_at">Oldest</option><option value="title">Title A–Z</option>
            <option value="-chunk_count">Most chunks</option><option value="-size_bytes">Largest</option>
          </NativeSelect>
        </div>
        <div className="px-4 pb-3">
          {docs.isPending ? <Loading /> : docs.error ? <ErrorNote error={docs.error} className="my-3" /> : docs.data.data.length === 0 ? (
            <EmptyState className="my-4" icon={Library} title={filtered ? "No documents match these filters" : "No documents yet"}
              description={filtered ? "Clear a filter or try a different search." : "Upload files to start building the knowledge base."}
              action={filtered ? <Button variant="outline" size="sm" onClick={() => { setQ(""); router.replace(pathname); }}>Clear filters</Button> : undefined} />
          ) : (
            <>
              <DocumentsTable rows={docs.data.data} />
              <Pager meta={docs.data.meta} onPage={(p) => setParam("page", String(p))} />
            </>
          )}
        </div>
      </Panel>
      <UploadDialog open={uploading} onOpenChange={(o) => !o && setParam("upload", null)} sources={sources.data?.data?.filter((s: any) => s.source_type === "upload")} />
    </div>
  );
}
