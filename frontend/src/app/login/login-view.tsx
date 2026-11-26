"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Loader2 } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { ErrorNote, Field } from "@/components/nexus/ui";
import { NexusWordmark } from "@/components/shell/logo";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, setWorkspaceId } from "@/lib/api";
import { cn } from "@/lib/utils";

type Demo = { enabled: boolean; workspace: string | null; password: string; personas: { key: string; email: string; name: string; description: string }[] };

const PIPELINE = ["Extract", "Chunk", "Embed", "BM25 + dense", "Fuse (RRF)", "Rerank", "Cite"];

export function LoginView() {
  const params = useSearchParams();
  const next = params.get("next") || "/overview";
  const [mode, setMode] = useState<"signin" | "register">("signin");
  const [form, setForm] = useState({ email: "", password: "", name: "", workspace_name: "" });
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const demo = useQuery<Demo>({ queryKey: ["demo"], queryFn: () => api("/auth/demo", { workspace: false }) });

  async function finish(res: any) {
    const ws = res.user.workspaces[0];
    if (ws) setWorkspaceId(ws.id);
    window.location.href = next.startsWith("/") && !next.startsWith("//") ? next : "/overview";
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy("form");
    setError(null);
    try {
      const res = mode === "signin"
        ? await api("/auth/login", { body: { email: form.email, password: form.password }, workspace: false })
        : await api("/auth/register", { body: form, workspace: false });
      await finish(res);
    } catch (err) {
      setError(err);
      setBusy(null);
    }
  }

  async function demoLogin(key: string) {
    setBusy(key);
    setError(null);
    try {
      await finish(await api(`/auth/demo/${key}`, { method: "POST", workspace: false }));
    } catch (err) {
      setError(err);
      setBusy(null);
    }
  }

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  return (
    <div className="grid min-h-dvh bg-shell lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
      <div className="flex flex-col px-6 py-8 sm:px-12">
        <NexusWordmark />
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-10">
          <h1 className="font-heading text-2xl font-semibold text-ink">{mode === "signin" ? "Sign in to NEXUS" : "Create your workspace"}</h1>
          <p className="mt-1.5 text-sm text-ink-2">
            {mode === "signin" ? "Search, evaluate and monitor your company knowledge." : "You will be the owner of a new, empty workspace."}
          </p>
          <form onSubmit={submit} className="mt-7 space-y-4">
            {mode === "register" && (
              <>
                <Field label="Full name"><Input required value={form.name} onChange={set("name")} autoComplete="name" /></Field>
                <Field label="Workspace name" hint="Optional — defaults to your first name."><Input value={form.workspace_name} onChange={set("workspace_name")} /></Field>
              </>
            )}
            <Field label="Work email"><Input required type="email" value={form.email} onChange={set("email")} autoComplete="email" /></Field>
            <Field label="Password" hint={mode === "register" ? "At least 10 characters." : undefined}>
              <Input required type="password" minLength={mode === "register" ? 10 : undefined} value={form.password} onChange={set("password")}
                autoComplete={mode === "signin" ? "current-password" : "new-password"} />
            </Field>
            {error != null && <ErrorNote error={error} />}
            <Button type="submit" className="h-9 w-full" disabled={busy !== null}>
              {busy === "form" && <Loader2 className="animate-spin" />}
              {mode === "signin" ? "Sign in" : "Create account"}
            </Button>
          </form>
          <p className="mt-4 text-center text-[13px] text-ink-2">
            {mode === "signin" ? "New to NEXUS? " : "Already have an account? "}
            <button className="font-medium text-teal hover:underline" onClick={() => { setMode(mode === "signin" ? "register" : "signin"); setError(null); }}>
              {mode === "signin" ? "Create an account" : "Sign in"}
            </button>
          </p>

          {demo.data?.enabled && (
            <div className="mt-9">
              <div className="flex items-center gap-3">
                <div className="h-px flex-1 bg-line" />
                <span className="eyebrow">Explore the demo workspace</span>
                <div className="h-px flex-1 bg-line" />
              </div>
              <p className="mt-3 text-[12.5px] leading-relaxed text-ink-2">
                <span className="text-ink">{demo.data.workspace}</span> is a fictional company with a labelled evaluation set.
                Sign in as different roles to see permission-aware retrieval in action.
              </p>
              <div className="mt-3 space-y-2">
                {demo.data.personas.map((p) => (
                  <button
                    key={p.key}
                    onClick={() => demoLogin(p.key)}
                    disabled={busy !== null}
                    data-testid={`demo-${p.key}`}
                    className="group flex w-full items-center gap-3 rounded-md border border-line bg-shell-2 px-3 py-2.5 text-left transition-colors hover:border-teal/40 disabled:opacity-60"
                  >
                    <span className={cn("rounded px-1.5 py-0.5 font-mono text-[10px] uppercase",
                      p.key === "owner" ? "bg-teal/15 text-teal" : p.key === "member" ? "bg-[#338ced]/15 text-[#7fb2ef]" : "bg-white/[0.06] text-ink-2")}>{p.key}</span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-[13px] font-medium text-ink">{p.name}</span>
                      <span className="block truncate text-[11.5px] text-ink-2">{p.description}</span>
                    </span>
                    {busy === p.key ? <Loader2 className="size-4 animate-spin text-ink-2" /> : <ArrowRight className="size-4 text-ink-3 group-hover:text-teal" />}
                  </button>
                ))}
              </div>
              <p className="mt-2.5 font-mono text-[11px] text-ink-3">Demo password for all personas: {demo.data.password}</p>
            </div>
          )}
        </div>
        <p className="text-[11px] text-ink-3">Demo content describes a fictional company. No real customer data.</p>
      </div>

      <div className="relative hidden overflow-hidden border-l border-line bg-shell-2 lg:block">
        <div className="rule-grid absolute inset-0 opacity-60" aria-hidden />
        <div className="relative flex h-full flex-col justify-center px-14 py-16">
          <div className="eyebrow text-teal">Retrieval you can measure</div>
          <h2 className="mt-3 max-w-lg font-heading text-[32px] font-semibold leading-[1.15] text-ink">
            Every answer traceable to a passage. Every pipeline change measured.
          </h2>
          <ol className="mt-10 max-w-md space-y-0">
            {PIPELINE.map((s, i) => (
              <li key={s} className="flex items-center gap-4">
                <div className="flex flex-col items-center">
                  <span className={cn("grid size-7 place-items-center rounded-full border font-mono text-[11px]",
                    i === PIPELINE.length - 1 ? "border-teal bg-teal/15 text-teal" : "border-line-strong bg-panel text-ink-2")}>{i + 1}</span>
                  {i < PIPELINE.length - 1 && <span className="h-4 w-px bg-line-strong" />}
                </div>
                <span className="-mt-4 text-sm text-ink-2 first:mt-0" style={{ marginTop: i < PIPELINE.length - 1 ? -16 : 0 }}>{s}</span>
              </li>
            ))}
          </ol>
          <div className="mt-10 grid max-w-lg grid-cols-3 gap-px overflow-hidden rounded-lg border border-line bg-line">
            {[["Precision@k", "from labels"], ["MRR · nDCG", "rank-aware"], ["p95 latency", "per stage"]].map(([a, b]) => (
              <div key={a} className="bg-panel px-4 py-3">
                <div className="font-mono text-[12px] text-ink">{a}</div>
                <div className="text-[11px] text-ink-3">{b}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
