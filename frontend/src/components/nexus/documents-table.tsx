"use client";

import Link from "next/link";
import { Lock } from "lucide-react";
import { fmtBytes, fmtNum, timeAgo } from "@/lib/format";
import { StatusBadge, Tag } from "./ui";

export function DocumentsTable({ rows, showSource = true }: { rows: any[]; showSource?: boolean }) {
  return (
    <div className="scroll-thin overflow-x-auto">
      <table className="w-full min-w-[760px] text-[13px]">
        <thead>
          <tr className="border-b border-line text-left text-[11.5px] text-ink-3">
            <th className="py-2 pr-3 font-medium">Document</th>
            <th className="px-3 py-2 font-medium">Type</th>
            {showSource && <th className="px-3 py-2 font-medium">Source</th>}
            <th className="px-3 py-2 font-medium">Status</th>
            <th className="px-3 py-2 text-right font-medium">Chunks</th>
            <th className="px-3 py-2 text-right font-medium">Size</th>
            <th className="py-2 pl-3 text-right font-medium">Uploaded</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((d) => (
            <tr key={d.id} className="border-b border-line last:border-0 hover:bg-white/[0.02]">
              <td className="max-w-[360px] py-2.5 pr-3">
                <Link href={`/documents/${d.id}`} className="flex items-center gap-1.5 font-medium text-ink hover:text-teal">
                  {d.visibility === "restricted" && <Lock className="size-3 shrink-0 text-amber" aria-label="Restricted" />}
                  <span className="truncate">{d.title}</span>
                </Link>
                <div className="truncate font-mono text-[11px] text-ink-3">{d.filename}</div>
                {d.status === "failed" && d.error && <div className="mt-0.5 line-clamp-1 text-[11.5px] text-danger">{d.error}</div>}
              </td>
              <td className="px-3 py-2.5"><Tag>{d.source_type}</Tag></td>
              {showSource && <td className="max-w-[180px] truncate px-3 py-2.5 text-ink-2">{d.source_name}</td>}
              <td className="px-3 py-2.5"><StatusBadge status={d.status} /></td>
              <td className="px-3 py-2.5 text-right font-mono tabular text-ink">{fmtNum(d.chunk_count)}</td>
              <td className="px-3 py-2.5 text-right font-mono tabular text-ink-2">{fmtBytes(d.size_bytes)}</td>
              <td className="py-2.5 pl-3 text-right text-ink-2">{timeAgo(d.uploaded_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Pager({ meta, onPage }: { meta: { page: number; page_size: number; total: number }; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(meta.total / meta.page_size));
  if (meta.total === 0) return null;
  const from = (meta.page - 1) * meta.page_size + 1;
  const to = Math.min(meta.total, meta.page * meta.page_size);
  return (
    <div className="flex items-center justify-between pt-3 text-[12px] text-ink-2">
      <span className="tabular">{from}–{to} of {fmtNum(meta.total)}</span>
      <div className="flex gap-1">
        <button disabled={meta.page <= 1} onClick={() => onPage(meta.page - 1)} className="rounded border border-line px-2 py-1 hover:border-line-strong disabled:opacity-40">Previous</button>
        <button disabled={meta.page >= pages} onClick={() => onPage(meta.page + 1)} className="rounded border border-line px-2 py-1 hover:border-line-strong disabled:opacity-40">Next</button>
      </div>
    </div>
  );
}
