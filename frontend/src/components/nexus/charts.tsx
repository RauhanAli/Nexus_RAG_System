"use client";

import { Table2, BarChart3 } from "lucide-react";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { cn } from "@/lib/utils";

/** Categorical series, validated against the dark panel surface (#162437). Fixed order: never cycled. */
export const SERIES = ["#16A985", "#CB8A26", "#338CED", "#E24D8B", "#8C7FE8"] as const;
/** Status colours are reserved for state and always ship with a label. */
export const STATUS_COLOR = { good: "#16A985", bad: "#E5717A" } as const;

const AXIS = { stroke: "rgba(255,255,255,0.09)", tick: { fill: "#99A8B8", fontSize: 11 }, tickLine: false } as const;

export type Series = { key: string; label: string; color?: string };

export function Legend({ series, className }: { series: Series[]; className?: string }) {
  if (series.length < 2) return null;
  return (
    <ul className={cn("flex flex-wrap items-center gap-x-4 gap-y-1 text-[11.5px] text-ink-2", className)}>
      {series.map((s, i) => (
        <li key={s.key} className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-[3px]" style={{ background: s.color ?? SERIES[i] }} aria-hidden />
          {s.label}
        </li>
      ))}
    </ul>
  );
}

function TooltipBox({ active, payload, label, fmt, labelFmt }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border border-line-strong bg-panel-raised px-2.5 py-2 text-[12px] shadow-lg">
      <div className="mb-1 font-medium text-ink">{labelFmt ? labelFmt(label) : label}</div>
      {payload.map((p: any) => (
        <div key={p.dataKey} className="flex items-center gap-2 text-ink-2">
          <span className="size-2 rounded-[2px]" style={{ background: p.color ?? p.payload?.fill }} />
          <span className="flex-1">{p.name}</span>
          <span className="font-mono tabular text-ink">{fmt ? fmt(p.value) : p.value}</span>
        </div>
      ))}
    </div>
  );
}

/** Small data table shown in place of the chart (accessibility + exact values). */
function DataTable({ data, xKey, xLabel, series, fmt }: { data: any[]; xKey: string; xLabel: string; series: Series[]; fmt: (v: any) => string }) {
  return (
    <div className="scroll-thin max-h-[320px] overflow-auto">
      <table className="w-full text-[12px]">
        <thead className="sticky top-0 bg-panel text-ink-3">
          <tr><th className="py-1.5 pr-3 text-left font-medium">{xLabel}</th>{series.map((s) => <th key={s.key} className="py-1.5 pl-3 text-right font-medium">{s.label}</th>)}</tr>
        </thead>
        <tbody>
          {data.map((r, i) => (
            <tr key={i} className="border-t border-line">
              <td className="py-1.5 pr-3 text-ink-2">{r[xKey]}</td>
              {series.map((s) => <td key={s.key} className="py-1.5 pl-3 text-right font-mono tabular text-ink">{fmt(r[s.key])}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ChartFrame({ title, subtitle, series, children, table, actions, className }: {
  title: string; subtitle?: React.ReactNode; series: Series[]; children: React.ReactNode; table: React.ReactNode; actions?: React.ReactNode; className?: string;
}) {
  const [asTable, setAsTable] = useState(false);
  return (
    <section className={cn("flex flex-col rounded-lg border border-line bg-panel", className)}>
      <header className="flex items-start justify-between gap-3 px-4 pt-3.5">
        <div className="min-w-0">
          <h2 className="font-heading text-[13.5px] font-semibold text-ink">{title}</h2>
          {subtitle && <p className="mt-0.5 text-xs text-ink-2">{subtitle}</p>}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {actions}
          <button
            onClick={() => setAsTable((v) => !v)}
            className="grid size-7 place-items-center rounded text-ink-3 hover:bg-white/5 hover:text-ink"
            aria-label={asTable ? "Show chart" : "Show data table"}
            title={asTable ? "Show chart" : "Show data table"}
          >
            {asTable ? <BarChart3 className="size-3.5" /> : <Table2 className="size-3.5" />}
          </button>
        </div>
      </header>
      <Legend series={series} className="px-4 pt-2" />
      <div className="flex-1 px-2 pt-2 pb-3">{asTable ? <div className="px-2">{table}</div> : children}</div>
    </section>
  );
}

export function BarChartCard({
  title, subtitle, data, xKey, xLabel = "", series, stacked = false, horizontal = false, height = 220, fmt = (v) => String(v ?? "—"),
  yDomain, actions, className, colorBy,
}: {
  title: string; subtitle?: React.ReactNode; data: any[]; xKey: string; xLabel?: string; series: Series[]; stacked?: boolean; horizontal?: boolean;
  height?: number; fmt?: (v: any) => string; yDomain?: [number, number]; actions?: React.ReactNode; className?: string;
  /** Optional per-row colour (e.g. status) for single-series charts. */
  colorBy?: (row: any) => string;
}) {
  const s = series.map((x, i) => ({ ...x, color: x.color ?? SERIES[i] }));
  const radius: [number, number, number, number] = horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0];
  return (
    <ChartFrame title={title} subtitle={subtitle} series={s} actions={actions} className={className}
      table={<DataTable data={data} xKey={xKey} xLabel={xLabel || "Category"} series={s} fmt={fmt} />}>
      <div style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout={horizontal ? "vertical" : "horizontal"} barCategoryGap={horizontal ? 6 : "22%"} barGap={2}
            margin={{ top: 4, right: 12, bottom: 0, left: horizontal ? 4 : -12 }}>
            <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={horizontal} horizontal={!horizontal} />
            {horizontal ? (
              <>
                <XAxis type="number" {...AXIS} tickFormatter={fmt} domain={yDomain ?? [0, "auto"]} />
                <YAxis type="category" dataKey={xKey} {...AXIS} width={128} interval={0} />
              </>
            ) : (
              <>
                <XAxis dataKey={xKey} {...AXIS} interval="preserveStartEnd" minTickGap={8} />
                <YAxis {...AXIS} tickFormatter={fmt} domain={yDomain ?? [0, "auto"]} allowDecimals={false} width={48} />
              </>
            )}
            <Tooltip cursor={{ fill: "rgba(255,255,255,0.04)", stroke: "none" }} content={<TooltipBox fmt={fmt} />} />
            {s.map((x, i) => (
              <Bar key={x.key} dataKey={x.key} name={x.label} fill={x.color} stackId={stacked ? "s" : undefined}
                radius={stacked && i < s.length - 1 ? 0 : radius} maxBarSize={horizontal ? 16 : 28}
                stroke={stacked ? "#162437" : undefined} strokeWidth={stacked ? 2 : 0} isAnimationActive={false}>
                {colorBy && data.map((row, j) => <Cell key={j} fill={colorBy(row)} />)}
              </Bar>
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </ChartFrame>
  );
}
