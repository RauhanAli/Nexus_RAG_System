"use client";

import { Tag } from "./ui";

export function StageChips({ cfg }: { cfg: any }) {
  const chips = [
    { on: cfg.dense_enabled, label: `dense k=${cfg.dense_top_k}` },
    { on: cfg.sparse_enabled, label: `bm25 k=${cfg.bm25_top_k}` },
    { on: cfg.dense_enabled && cfg.sparse_enabled, label: cfg.fusion_strategy === "rrf" ? `rrf k=${cfg.rrf_k}` : "weighted" },
    { on: cfg.rerank_provider !== "none", label: `rerank ${cfg.rerank_provider}` },
    { on: true, label: `top ${cfg.final_top_k} → ${cfg.generation_provider}` },
  ];
  return (
    <div className="flex flex-wrap items-center gap-1">
      {chips.filter((c) => c.on).map((c, i, a) => (
        <span key={c.label} className="flex items-center gap-1">
          <Tag>{c.label}</Tag>{i < a.length - 1 && <span className="text-ink-3">→</span>}
        </span>
      ))}
    </div>
  );
}

/** Human-readable diff between two pipeline configs. */
export function configDiff(a: Record<string, any> | undefined, b: Record<string, any>): { key: string; from: any; to: any }[] {
  if (!a) return [];
  return Object.keys({ ...a, ...b }).filter((k) => JSON.stringify(a[k]) !== JSON.stringify(b[k])).map((k) => ({ key: k, from: a[k], to: b[k] }));
}
