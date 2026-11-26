"use client";

import { Check, ChevronsUpDown, LogOut, PanelLeftClose, PanelLeftOpen, Plus } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import { cn } from "@/lib/utils";
import { NexusMark, NexusWordmark } from "./logo";
import { NAV } from "./nav";

export function initials(name: string) {
  return name.split(/\s+/).map((p) => p[0]).slice(0, 2).join("").toUpperCase();
}

export function Avatar({ name, className }: { name: string; className?: string }) {
  return (
    <span className={cn("grid size-7 shrink-0 place-items-center rounded-full bg-[#1f3149] font-heading text-[11px] font-semibold text-ink ring-1 ring-line-strong", className)}>
      {initials(name)}
    </span>
  );
}

function WorkspaceSwitcher({ collapsed }: { collapsed: boolean }) {
  const { me, workspace, switchWorkspace } = useSession();
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);

  async function create() {
    setBusy(true);
    try {
      const ws = await api<{ id: string }>("/workspaces", { method: "POST", body: { name }, workspace: false });
      setCreating(false);
      setName("");
      switchWorkspace(ws.id);
      toast.success("Workspace created");
    } catch (e: any) {
      toast.error(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger
          className={cn("flex w-full items-center gap-2.5 rounded-md border border-line bg-shell px-2 py-1.5 text-left outline-none hover:border-line-strong focus-visible:ring-2 focus-visible:ring-ring/50", collapsed && "justify-center px-1")}
          aria-label="Switch workspace"
        >
          <span className="grid size-6 shrink-0 place-items-center rounded bg-teal/15 font-heading text-[11px] font-bold text-teal">
            {workspace.name[0]}
          </span>
          {!collapsed && (
            <>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[12.5px] font-medium text-ink">{workspace.name}</span>
                <span className="block text-[10.5px] capitalize text-ink-3">{workspace.role}{workspace.is_demo && " · demo"}</span>
              </span>
              <ChevronsUpDown className="size-3.5 text-ink-3" />
            </>
          )}
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-64">
          <DropdownMenuGroup>
            <DropdownMenuLabel>Workspaces</DropdownMenuLabel>
            {me.workspaces.map((w) => (
              <DropdownMenuItem key={w.id} onClick={() => switchWorkspace(w.id)}>
                <span className="min-w-0 flex-1 truncate">{w.name}</span>
                <span className="text-[10.5px] capitalize text-ink-3">{w.role}</span>
                {w.id === workspace.id && <Check className="size-3.5 text-teal" />}
              </DropdownMenuItem>
            ))}
          </DropdownMenuGroup>
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={() => setCreating(true)}>
            <Plus className="size-3.5" /> New workspace
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>New workspace</DialogTitle>
            <DialogDescription>Workspaces are fully isolated: documents, indexes, pipelines and evaluations never cross workspace boundaries.</DialogDescription>
          </DialogHeader>
          <Input autoFocus placeholder="e.g. Customer Support" value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === "Enter" && name.trim() && create()} />
          <DialogFooter>
            <Button variant="ghost" onClick={() => setCreating(false)}>Cancel</Button>
            <Button disabled={!name.trim() || busy} onClick={create}>Create workspace</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

export function SidebarBody({ collapsed = false, onToggle, onNavigate }: { collapsed?: boolean; onToggle?: () => void; onNavigate?: () => void }) {
  const pathname = usePathname();
  const { me, logout } = useSessionWithLogout();
  return (
    <div className="flex h-full flex-col">
      <div className={cn("flex h-14 items-center border-b border-line px-4", collapsed && "justify-center px-2")}>
        <Link href="/overview" onClick={onNavigate} aria-label="NEXUS home">{collapsed ? <NexusMark /> : <NexusWordmark />}</Link>
      </div>
      <div className={cn("px-3 pt-3", collapsed && "px-2")}>
        <WorkspaceSwitcher collapsed={collapsed} />
      </div>
      <nav className="scroll-thin flex-1 overflow-y-auto px-3 py-3" aria-label="Primary">
        {NAV.map((s) => (
          <div key={s.section} className="mb-4">
            {!collapsed ? <div className="eyebrow mb-1.5 px-2">{s.section}</div> : <div className="mx-auto mb-2 h-px w-6 bg-line" />}
            <ul className="space-y-0.5">
              {s.items.map((item) => {
                const active = pathname === item.href || pathname.startsWith(item.href + "/");
                const Icon = item.icon;
                const link = (
                  <Link
                    href={item.href}
                    onClick={onNavigate}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "relative flex h-8 items-center gap-2.5 rounded-md px-2 text-[13px] transition-colors",
                      active ? "bg-white/[0.06] font-medium text-ink" : "text-ink-2 hover:bg-white/[0.035] hover:text-ink",
                      collapsed && "justify-center px-0",
                    )}
                  >
                    {active && <span className="absolute top-1.5 bottom-1.5 -left-3 w-[3px] rounded-r bg-teal" aria-hidden />}
                    <Icon className={cn("size-4 shrink-0", active ? "text-teal" : "text-ink-3")} />
                    {!collapsed && <span className="truncate">{item.label}</span>}
                  </Link>
                );
                return (
                  <li key={item.href}>
                    {collapsed ? (
                      <Tooltip>
                        <TooltipTrigger render={link} />
                        <TooltipContent side="right">{item.label}</TooltipContent>
                      </Tooltip>
                    ) : link}
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>
      <div className={cn("border-t border-line p-3", collapsed && "px-2")}>
        <div className={cn("flex items-center gap-2.5", collapsed && "flex-col")}>
          <Avatar name={me.name} />
          {!collapsed && (
            <div className="min-w-0 flex-1">
              <div className="truncate text-[12.5px] font-medium text-ink">{me.name}</div>
              <div className="truncate text-[11px] text-ink-3">{me.email}</div>
            </div>
          )}
          <Tooltip>
            <TooltipTrigger render={<Button variant="ghost" size="icon-sm" onClick={logout} aria-label="Sign out" />}>
              <LogOut className="size-3.5" />
            </TooltipTrigger>
            <TooltipContent>Sign out</TooltipContent>
          </Tooltip>
        </div>
        {onToggle && (
          <button
            onClick={onToggle}
            className={cn("mt-3 flex w-full items-center gap-2 rounded-md px-2 py-1 text-[11.5px] text-ink-3 hover:bg-white/[0.04] hover:text-ink-2", collapsed && "justify-center px-0")}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <PanelLeftOpen className="size-3.5" /> : <><PanelLeftClose className="size-3.5" /> Collapse</>}
          </button>
        )}
      </div>
    </div>
  );
}

export function useSessionWithLogout() {
  const s = useSession();
  async function logout() {
    try {
      await api("/auth/logout", { method: "POST", workspace: false });
    } finally {
      window.location.href = "/login";
    }
  }
  return { ...s, logout };
}
