"use client";

import { useQueryClient } from "@tanstack/react-query";
import { FileUp, Loader2, X } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api, ApiError } from "@/lib/api";
import { fmtBytes } from "@/lib/format";
import { cn } from "@/lib/utils";
import { ErrorNote, Field, NativeSelect, Notice } from "./ui";

const ACCEPT = ".pdf,.docx,.txt,.md,.markdown,.csv";
const EXT_OK = /\.(pdf|docx|txt|md|markdown|csv)$/i;

export function UploadDialog({ open, onOpenChange, sourceId, sources }: {
  open: boolean; onOpenChange: (o: boolean) => void; sourceId?: string; sources?: { id: string; name: string }[];
}) {
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [drag, setDrag] = useState(false);
  const [visibility, setVisibility] = useState("workspace");
  const [target, setTarget] = useState(sourceId ?? "");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: number; errors: { filename: string; message: string }[] } | null>(null);
  const [error, setError] = useState<unknown>(null);

  function add(list: FileList | null) {
    if (!list) return;
    setResult(null);
    setFiles((prev) => [...prev, ...Array.from(list).filter((f) => !prev.some((p) => p.name === f.name && p.size === f.size))].slice(0, 20));
  }

  async function upload() {
    setBusy(true);
    setError(null);
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    form.append("visibility", visibility);
    if (target) form.append("source_id", target);
    try {
      const res = await api<{ data: any[]; errors: any[] }>("/documents/upload", { method: "POST", form });
      setResult({ ok: res.data.length, errors: res.errors });
      setFiles([]);
      toast.success(`${res.data.length} document${res.data.length === 1 ? "" : "s"} queued for ingestion`);
      qc.invalidateQueries();
      if (!res.errors.length) onOpenChange(false);
    } catch (e) {
      if (e instanceof ApiError && Array.isArray(e.details)) setResult({ ok: 0, errors: e.details as any });
      else setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={(o) => { onOpenChange(o); if (!o) { setFiles([]); setResult(null); setError(null); } }}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Upload documents</DialogTitle>
          <DialogDescription>PDF, DOCX, TXT, Markdown or CSV · up to 20 files, 25 MB each. Files are validated, extracted, chunked and embedded in the background.</DialogDescription>
        </DialogHeader>
        <div
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); add(e.dataTransfer.files); }}
          onClick={() => input.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
          className={cn("flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed px-4 py-8 text-center transition-colors",
            drag ? "border-teal bg-teal/5" : "border-line-strong hover:border-teal/50")}
        >
          <FileUp className="mb-2 size-6 text-ink-2" />
          <div className="text-[13px] text-ink">Drop files here or <span className="text-teal">browse</span></div>
          <div className="mt-1 font-mono text-[11px] text-ink-3">{ACCEPT.replaceAll(",", " ")}</div>
          <input ref={input} type="file" multiple accept={ACCEPT} className="hidden" data-testid="upload-input" onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
        </div>
        {files.length > 0 && (
          <ul className="scroll-thin max-h-40 space-y-1 overflow-y-auto">
            {files.map((f) => (
              <li key={f.name + f.size} className="flex items-center gap-2 rounded border border-line px-2 py-1.5 text-[12.5px]">
                <span className={cn("min-w-0 flex-1 truncate", !EXT_OK.test(f.name) && "text-danger")}>{f.name}</span>
                <span className="font-mono text-[11px] text-ink-3">{fmtBytes(f.size)}</span>
                <button onClick={() => setFiles(files.filter((x) => x !== f))} aria-label={`Remove ${f.name}`} className="text-ink-3 hover:text-ink"><X className="size-3.5" /></button>
              </li>
            ))}
          </ul>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          {!sourceId && sources && (
            <Field label="Source">
              <NativeSelect value={target} onChange={(e) => setTarget(e.target.value)}>
                <option value="">Direct uploads</option>
                {sources.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </NativeSelect>
            </Field>
          )}
          <Field label="Visibility" hint={visibility === "restricted" ? "Only you (and admins) can retrieve these. Grant access from the document page." : "Everyone in the workspace."}>
            <NativeSelect value={visibility} onChange={(e) => setVisibility(e.target.value)}>
              <option value="workspace">Workspace</option>
              <option value="restricted">Restricted</option>
            </NativeSelect>
          </Field>
        </div>
        {result && result.errors.length > 0 && (
          <Notice tone="amber">
            {result.ok > 0 && <div>{result.ok} file(s) uploaded.</div>}
            {result.errors.map((e) => <div key={e.filename}><span className="font-medium">{e.filename}</span>: {e.message}</div>)}
          </Notice>
        )}
        {error != null && <ErrorNote error={error} />}
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>Close</Button>
          <Button onClick={upload} disabled={!files.length || busy} data-testid="upload-submit">
            {busy && <Loader2 className="animate-spin" />} Upload {files.length ? `${files.length} file${files.length > 1 ? "s" : ""}` : ""}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
