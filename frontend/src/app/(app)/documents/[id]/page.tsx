"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, CircleDashed, Hammer, Lock, Plus, RotateCcw, Trash2, X, XCircle } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { ConfirmButton } from "@/components/nexus/confirm";
import { ErrorNote, KV, Loading, Mono, NativeSelect, Notice, PageHeader, Panel, StatusBadge, Tag } from "@/components/nexus/ui";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { fmtBytes, fmtDate, fmtMs, fmtNum, shortId } from "@/lib/format";
import { useSession, wsKey } from "@/lib/session";
import { cn } from "@/lib/utils";

function pages(c: any) {
  if (c.page_start == null) return null;
  return c.page_start === c.page_end ? `p. ${c.page_start}` : `pp. ${c.page_start}–${c.page_end}`;
}

function ReadingSurface({ text, chunks, selected, onSelect }: { text: string; chunks: any[]; selected: any | null; onSelect: (c: any) => void }) {
  const mark = useRef<HTMLElement>(null);
  useEffect(() => { mark.current?.scrollIntoView({ block: "center", behavior: "smooth" }); }, [selected?.id]);
  const parts = selected ? [text.slice(0, selected.char_start), text.slice(selected.char_start, selected.char_end), text.slice(selected.char_end)] : [text];
  return (
    <div>
      {chunks.length > 0 && (
        <div className="mb-3">
          <div className="mb-1.5 flex items-center justify-between text-[11px] text-ink-3">
            <span>Chunk map · click a segment to highlight it in the text</span>
            {selected && <button onClick={() => onSelect(null)} className="flex items-center gap-1 hover:text-ink"><X className="size-3" /> Clear</button>}
          </div>
          <div className="flex h-3 w-full gap-[2px]" role="list" aria-label="Chunk boundaries">
            {chunks.map((c) => (
              <button key={c.id} role="listitem" title={`Chunk ${c.ordinal + 1} · ${c.token_count} tokens${pages(c) ? " · " + pages(c) : ""}`}
                aria-label={`Highlight chunk ${c.ordinal + 1}`}
                onClick={() => onSelect(c)} style={{ flexGrow: Math.max(1, c.char_end - c.char_start) }}
                className={cn("h-full min-w-1 rounded-[2px] transition-colors", selected?.id === c.id ? "bg-teal" : "bg-white/15 hover:bg-white/30")} />
            ))}
          </div>
        </div>
      )}
      <article className="paper scroll-thin max-h-[70vh] overflow-y-auto rounded-md px-6 py-6 sm:px-10 sm:py-8">
        <div className="mx-auto max-w-[72ch] font-[Georgia,'Iowan_Old_Style',serif] text-[15px] leading-[1.75] whitespace-pre-wrap text-paper-ink">
          {parts.length === 1 ? text : (
            <>
              {parts[0]}
              <mark ref={mark} className="rounded-sm bg-[#cdeee3] px-0.5 text-paper-ink ring-1 ring-[#16a985]/50">{parts[1]}</mark>
              {parts[2]}
            </>
          )}
          {!text && <span className="text-[#5b6875]">No extracted text.</span>}
        </div>
      </article>
    </div>
  );
}

function StageTimeline({ job }: { job: any }) {
  return (
    <ol className="relative space-y-0">
      {(job.stage_log ?? []).map((s: any, i: number) => {
        const Icon = s.status === "succeeded" ? CheckCircle2 : s.status === "failed" ? XCircle : CircleDashed;
        return (
          <li key={i} className="relative flex gap-3 pb-3 last:pb-0">
            {i < job.stage_log.length - 1 && <span className="absolute top-5 bottom-0 left-[7px] w-px bg-line-strong" aria-hidden />}
            <Icon className={cn("relative mt-0.5 size-[15px] shrink-0 bg-panel", s.status === "succeeded" ? "text-teal" : s.status === "failed" ? "text-danger" : "text-ink-3")} />
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2 text-[13px]">
                <span className="font-medium capitalize text-ink">{s.stage}</span>
                <span className="font-mono text-[11px] text-ink-3">{fmtMs(s.duration_ms)}</span>
              </div>
              {s.detail && Object.keys(s.detail).length > 0 && (
                <div className="mt-1 flex flex-wrap gap-1">
                  {Object.entries(s.detail).map(([k, v]) => (
                    <Tag key={k} tone={k === "error" ? "danger" : "neutral"}>{k}: {typeof v === "object" ? JSON.stringify(v) : String(v)}</Tag>
                  ))}
                </div>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function Permissions({ id, canManage }: { id: string; canManage: boolean }) {
  const qc = useQueryClient();
  const perms = useQuery({ queryKey: wsKey("doc-perms", id), queryFn: () => api(`/documents/${id}/permissions`) });
  const members = useQuery({ queryKey: wsKey("members"), queryFn: () => api("/workspaces/members"), enabled: canManage });
  const [draft, setDraft] = useState<{ visibility: string; grants: any[] } | null>(null);
  const [pick, setPick] = useState("");
  useEffect(() => { if (perms.data) setDraft({ visibility: perms.data.visibility, grants: perms.data.grants.map((g: any) => ({ ...g })) }); }, [perms.data]);
  const save = useMutation({
    mutationFn: () => api(`/documents/${id}/permissions`, { method: "PUT", body: { visibility: draft!.visibility, grants: draft!.grants.map((g) => ({ user_id: g.user_id ?? null, min_role: g.min_role ?? null })) } }),
    onSuccess: () => { toast.success("Permissions updated — applied to retrieval immediately"); qc.invalidateQueries(); },
    onError: (e) => toast.error(e.message),
  });
  if (!draft) return <Loading />;
  function addGrant() {
    if (!pick) return;
    const g = pick.startsWith("role:") ? { min_role: pick.slice(5) } : (() => { const m = members.data.find((x: any) => x.user_id === pick); return { user_id: m.user_id, user_name: m.name, user_email: m.email }; })();
    setDraft({ ...draft!, grants: [...draft!.grants, g] });
    setPick("");
  }
  return (
    <div className="space-y-4">
      <Notice tone="neutral">
        Permissions are enforced inside the retrieval query itself (dense, BM25 and context assembly), so restricted text never reaches ranking, the answer generator or traces for people without access.
        Admins and owners can always see every document.
      </Notice>
      <div className="flex items-center gap-3">
        <span className="w-24 text-[13px] text-ink-2">Visibility</span>
        <NativeSelect disabled={!canManage} value={draft.visibility} onChange={(e) => setDraft({ ...draft, visibility: e.target.value })}>
          <option value="workspace">Workspace — all members</option>
          <option value="restricted">Restricted — grants only</option>
        </NativeSelect>
      </div>
      {draft.visibility === "restricted" && (
        <div>
          <div className="mb-2 text-[13px] text-ink-2">Who else can retrieve it</div>
          <ul className="space-y-1.5">
            {draft.grants.length === 0 && <li className="text-[12.5px] text-ink-3">Nobody besides admins and owners.</li>}
            {draft.grants.map((g, i) => (
              <li key={i} className="flex items-center gap-2 rounded border border-line px-2.5 py-1.5 text-[13px]">
                {g.min_role ? <span>Everyone with role <Tag tone="blue">{g.min_role}</Tag> or higher</span> : <span>{g.user_name} <span className="text-ink-3">{g.user_email}</span></span>}
                {canManage && <button className="ml-auto text-ink-3 hover:text-danger" aria-label="Remove grant" onClick={() => setDraft({ ...draft, grants: draft.grants.filter((_, j) => j !== i) })}><X className="size-3.5" /></button>}
              </li>
            ))}
          </ul>
          {canManage && (
            <div className="mt-2 flex gap-2">
              <NativeSelect value={pick} onChange={(e) => setPick(e.target.value)} className="flex-1">
                <option value="">Add a person or role…</option>
                <optgroup label="Roles">{["viewer", "member", "admin"].map((r) => <option key={r} value={`role:${r}`}>{r} and above</option>)}</optgroup>
                <optgroup label="People">{members.data?.map((m: any) => <option key={m.user_id} value={m.user_id}>{m.name} ({m.role})</option>)}</optgroup>
              </NativeSelect>
              <Button variant="outline" size="sm" onClick={addGrant} disabled={!pick}><Plus /> Add</Button>
            </div>
          )}
        </div>
      )}
      {canManage ? (
        <Button size="sm" onClick={() => save.mutate()} disabled={save.isPending}>Save permissions</Button>
      ) : <p className="text-[12px] text-ink-3">Only admins and owners can change document permissions.</p>}
    </div>
  );
}

export default function DocumentPage() {
  const { id } = useParams<{ id: string }>();
  const params = useSearchParams();
  const router = useRouter();
  const qc = useQueryClient();
  const { can } = useSession();
  const doc = useQuery({ queryKey: wsKey("document", id), queryFn: () => api(`/documents/${id}`),
    refetchInterval: (q) => (["queued", "processing"].includes(q.state.data?.status) ? 2000 : false) });
  const content = useQuery({ queryKey: wsKey("doc-content", id, doc.data?.indexed_at), queryFn: () => api(`/documents/${id}/content`), enabled: !!doc.data });
  const chunks = useQuery({ queryKey: wsKey("doc-chunks", id, doc.data?.indexed_at), queryFn: () => api(`/documents/${id}/chunks?page_size=200`), enabled: doc.data?.status === "indexed" });
  const [selected, setSelected] = useState<any>(null);
  const [tab, setTab] = useState(params.get("chunk") ? "content" : "content");
  const wanted = params.get("chunk");
  useEffect(() => {
    if (wanted && chunks.data) setSelected(chunks.data.data.find((c: any) => c.id === wanted) ?? null);
  }, [wanted, chunks.data]);
  const done = (msg: string) => () => { toast.success(msg); qc.invalidateQueries(); };
  const retry = useMutation({ mutationFn: () => api(`/documents/${id}/retry`, { method: "POST" }), onSuccess: done("Retry queued"), onError: (e) => toast.error(e.message) });
  const reindex = useMutation({ mutationFn: () => api(`/documents/${id}/reindex`, { method: "POST" }), onSuccess: done("Re-indexing queued"), onError: (e) => toast.error(e.message) });
  const del = useMutation({ mutationFn: () => api(`/documents/${id}`, { method: "DELETE" }), onSuccess: () => { toast.success("Document deleted"); qc.invalidateQueries(); router.push("/documents"); } });
  const meta = useMemo(() => Object.entries(doc.data?.metadata ?? {}).filter(([k]) => !["demo_key"].includes(k)), [doc.data]);

  if (doc.isPending) return <Loading />;
  if (doc.error) return <ErrorNote error={doc.error} />;
  const d = doc.data;
  const latest = d.jobs[0];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow={`${d.source_name} · ${d.source_type.toUpperCase()}`}
        title={d.title}
        description={<span className="flex flex-wrap items-center gap-2"><StatusBadge status={d.status} />
          {d.visibility === "restricted" && <Tag tone="amber"><Lock className="size-3" /> restricted</Tag>}
          {d.metadata?.demo && <Tag tone="amber">DEMO DATA</Tag>}
          {d.metadata?.superseded_by && <Tag tone="amber">superseded</Tag>}
          <Mono>{d.filename}</Mono></span>}
        actions={can("member") && (
          <>
            {d.status === "failed" && <Button size="sm" onClick={() => retry.mutate()} disabled={retry.isPending}><RotateCcw /> Retry</Button>}
            {d.status === "indexed" && <Button size="sm" variant="outline" onClick={() => reindex.mutate()} disabled={reindex.isPending}><Hammer /> Re-index</Button>}
            {d.can_manage && <ConfirmButton size="sm" variant="destructive" title="Delete this document?" confirmLabel="Delete document"
              description="Removes the original file, extracted text, chunks and embeddings from every index. Evaluation labels that point to it will no longer match."
              onConfirm={() => del.mutateAsync()}><Trash2 /> Delete</ConfirmButton>}
          </>
        )}
      />
      {d.status === "failed" && <ErrorNote error={`Ingestion failed${latest?.stage ? ` at the ${latest.stage} stage` : ""}: ${d.error}`} />}
      {["queued", "processing"].includes(d.status) && <Notice tone="teal">Processing{latest?.stage ? ` — ${latest.stage}` : ""}… this page refreshes automatically.</Notice>}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
        <Tabs value={tab} onValueChange={(v) => setTab(v as string)}>
          <TabsList>
            <TabsTrigger value="content">Content</TabsTrigger>
            <TabsTrigger value="chunks">Chunks {chunks.data && <span className="ml-1 font-mono text-[11px] text-ink-3">{chunks.data.meta.total}</span>}</TabsTrigger>
            <TabsTrigger value="history">Processing history</TabsTrigger>
            <TabsTrigger value="access">Access</TabsTrigger>
          </TabsList>
          <TabsContent value="content" className="mt-3">
            {content.isPending ? <Loading /> : <ReadingSurface text={content.data?.text ?? ""} chunks={chunks.data?.data ?? []} selected={selected} onSelect={setSelected} />}
          </TabsContent>
          <TabsContent value="chunks" className="mt-3 space-y-2">
            <p className="text-[12px] text-ink-3">Chunks in the document&apos;s default index. The context header (title and section path) is indexed with each chunk for BM25 and embeddings.</p>
            {chunks.data?.data.map((c: any) => (
              <div key={c.id} className={cn("rounded-md border bg-panel p-3", selected?.id === c.id ? "border-teal/60" : "border-line")}>
                <div className="mb-1.5 flex flex-wrap items-center gap-1.5">
                  <Tag tone="teal">#{c.ordinal + 1}</Tag>
                  {pages(c) && <Tag>{pages(c)}</Tag>}
                  <Tag>{c.token_count} tok</Tag>
                  <Tag>{c.char_start}–{c.char_end}</Tag>
                  <Tag tone={c.embedded ? "neutral" : "amber"}>{c.embedded ? `vector ${c.embedding_dim}d` : "not embedded"}</Tag>
                  <button className="ml-auto text-[11.5px] text-teal hover:underline" onClick={() => { setSelected(c); setTab("content"); }}>Show in document</button>
                </div>
                {c.context_header && <div className="mb-1 truncate font-mono text-[11px] text-ink-3" title={c.context_header}>{c.context_header}</div>}
                <p className="line-clamp-4 text-[13px] leading-relaxed whitespace-pre-wrap text-ink-2">{c.text}</p>
              </div>
            ))}
            {d.status !== "indexed" && <p className="text-[13px] text-ink-2">Chunks are available once the document is indexed.</p>}
          </TabsContent>
          <TabsContent value="history" className="mt-3 space-y-3">
            {d.jobs.map((j: any) => (
              <Panel key={j.id} title={<span className="flex items-center gap-2">{j.kind === "ingest" ? "Ingestion" : j.kind === "reindex" ? "Re-index" : j.kind} · attempt {j.attempt} <StatusBadge status={j.status} /></span>}
                subtitle={`${fmtDate(j.created_at)}${j.finished_at && j.started_at ? ` · ${fmtMs(new Date(j.finished_at).getTime() - new Date(j.started_at).getTime())} total` : ""}`}
                actions={j.trace_id && <Link href={`/observability/traces/${j.trace_id}`} className="font-mono text-[11.5px] text-teal hover:underline">trace {j.trace_id.slice(0, 8)}</Link>}>
                {j.error && <ErrorNote className="mb-3" error={j.error} />}
                <StageTimeline job={j} />
              </Panel>
            ))}
          </TabsContent>
          <TabsContent value="access" className="mt-3">
            <Panel><Permissions id={id} canManage={d.can_manage} /></Panel>
          </TabsContent>
        </Tabs>

        <div className="space-y-4">
          <Panel title="Document">
            <KV items={[
              ["Uploaded", fmtDate(d.uploaded_at)], ["By", d.uploaded_by_name ?? "—"], ["Indexed", fmtDate(d.indexed_at)],
              ["Size", fmtBytes(d.size_bytes)], ["Characters", fmtNum(d.char_count)], ["Pages", d.page_count ?? (d.source_type === "pdf" ? "—" : "n/a")],
              ["MIME", <Mono key="m">{d.mime_type}</Mono>], ["SHA-256", <Mono key="h" title={d.content_hash}>{d.content_hash.slice(0, 16)}…</Mono>],
              ["ID", <Mono key="i">{shortId(d.id)}</Mono>],
            ]} />
          </Panel>
          <Panel title="Index status" subtitle="Chunks and embeddings per knowledge index">
            <ul className="space-y-3">
              {d.index_status.map((i: any) => (
                <li key={i.index_id} className="text-[12.5px]">
                  <div className="flex items-center gap-2">
                    <span className="truncate font-medium text-ink">{i.index_name}</span>
                    {i.is_default && <Tag tone="teal">default</Tag>}
                    <span className="ml-auto"><StatusBadge status={i.index_status} /></span>
                  </div>
                  <div className="mt-0.5 font-mono text-[11px] text-ink-3">{i.chunks} chunks · {i.embeddings} vectors · {i.chunk_size}/{i.chunk_overlap} tok</div>
                </li>
              ))}
            </ul>
          </Panel>
          {meta.length > 0 && (
            <Panel title="Metadata">
              <KV items={meta.map(([k, v]) => [k.replace(/_/g, " "), typeof v === "object" ? <Mono key={k}>{JSON.stringify(v)}</Mono> : String(v)])} />
            </Panel>
          )}
        </div>
      </div>
    </div>
  );
}
