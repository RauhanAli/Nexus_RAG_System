"use client";

import { useQuery } from "@tanstack/react-query";
import { Bell, ChevronRight, LogOut, Menu, Search, Settings, UserRound } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { api } from "@/lib/api";
import { timeAgo } from "@/lib/format";
import { wsKey } from "@/lib/session";
import { cn } from "@/lib/utils";
import { crumbs } from "./nav";
import { Avatar, useSessionWithLogout } from "./sidebar";

type Notification = { id: string; level: "info" | "warning" | "error"; title: string; body: string; href: string | null; at: string };

function Notifications() {
  const router = useRouter();
  const { data = [] } = useQuery<Notification[]>({ queryKey: wsKey("notifications"), queryFn: () => api("/notifications"), refetchInterval: 30_000 });
  const seenKey = "nexus.notifications.seen";
  const seen = typeof window !== "undefined" ? window.localStorage.getItem(seenKey) : null;
  const unread = data.filter((n) => !seen || n.at > seen).length;
  return (
    <Popover onOpenChange={(o) => { if (o && data[0]) window.localStorage.setItem(seenKey, data[0].at); }}>
      <PopoverTrigger render={<Button variant="ghost" size="icon" aria-label={`Notifications${unread ? `, ${unread} unread` : ""}`} className="relative" />}>
        <Bell className="size-4" />
        {unread > 0 && <span className="absolute top-1.5 right-1.5 size-2 rounded-full bg-amber ring-2 ring-shell" />}
      </PopoverTrigger>
      <PopoverContent align="end" className="w-88 p-0">
        <div className="border-b border-line px-3 py-2.5 font-heading text-[13px] font-semibold">Notifications</div>
        <ul className="scroll-thin max-h-96 overflow-y-auto">
          {data.length === 0 && <li className="px-3 py-6 text-center text-[13px] text-ink-2">Nothing yet. Ingestion and evaluation events appear here.</li>}
          {data.map((n) => (
            <li key={n.id}>
              <button
                className="flex w-full gap-2.5 border-b border-line px-3 py-2.5 text-left last:border-0 hover:bg-white/[0.04]"
                onClick={() => n.href && router.push(n.href)}
              >
                <span className={cn("mt-1.5 size-1.5 shrink-0 rounded-full", n.level === "error" ? "bg-danger" : n.level === "warning" ? "bg-amber" : "bg-teal")} />
                <span className="min-w-0 flex-1">
                  <span className="block text-[12.5px] font-medium text-ink">{n.title}</span>
                  {n.body && <span className="block truncate text-[11.5px] text-ink-2">{n.body}</span>}
                  <span className="mt-0.5 block text-[10.5px] text-ink-3">{timeAgo(n.at)}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      </PopoverContent>
    </Popover>
  );
}

export function Topbar({ onMenu, onSearch }: { onMenu: () => void; onSearch: () => void }) {
  const pathname = usePathname();
  const { me, workspace, logout } = useSessionWithLogout();
  const items = crumbs(pathname);
  const isMac = typeof navigator !== "undefined" && /Mac/.test(navigator.platform);
  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-line bg-shell/95 px-4 backdrop-blur-sm md:px-6">
      <Button variant="ghost" size="icon" className="lg:hidden" onClick={onMenu} aria-label="Open navigation">
        <Menu className="size-4" />
      </Button>
      <nav aria-label="Breadcrumb" className="min-w-0 flex-1">
        <ol className="flex min-w-0 items-center gap-1 text-[12.5px]">
          {items.map((c, i) => (
            <li key={i} className={cn("flex min-w-0 items-center gap-1", i < items.length - 2 && "hidden sm:flex")}>
              {i > 0 && <ChevronRight className="size-3 shrink-0 text-ink-3" aria-hidden />}
              {c.href ? (
                <Link href={c.href} className={cn("truncate text-ink-2 hover:text-ink", c.mono && "font-mono text-[11.5px]")}>{c.label}</Link>
              ) : (
                <span aria-current={i === items.length - 1 ? "page" : undefined}
                  className={cn("truncate", i === items.length - 1 ? "font-medium text-ink" : "text-ink-3", c.mono && "font-mono text-[11.5px]")}>{c.label}</span>
              )}
            </li>
          ))}
        </ol>
      </nav>
      <button
        onClick={onSearch}
        className="hidden h-8 w-72 items-center gap-2 rounded-md border border-line bg-shell-2 px-2.5 text-[12.5px] text-ink-3 hover:border-line-strong md:flex"
        aria-label="Open global search"
      >
        <Search className="size-3.5" />
        <span className="flex-1 text-left">Search or ask…</span>
        <kbd className="rounded border border-line bg-panel px-1.5 font-mono text-[10.5px] text-ink-2">{isMac ? "⌘" : "Ctrl"} K</kbd>
      </button>
      <Button variant="ghost" size="icon" className="md:hidden" onClick={onSearch} aria-label="Search">
        <Search className="size-4" />
      </Button>
      <Notifications />
      <DropdownMenu>
        <DropdownMenuTrigger className="rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring/50" aria-label="User menu">
          <Avatar name={me.name} />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-60">
          <DropdownMenuGroup>
            <DropdownMenuLabel>
              <div className="text-[13px] font-medium text-ink">{me.name}</div>
              <div className="text-[11.5px] font-normal text-ink-2">{me.email}</div>
              <div className="mt-1 text-[11px] font-normal capitalize text-ink-3">{workspace.role} · {workspace.name}</div>
            </DropdownMenuLabel>
          </DropdownMenuGroup>
          <DropdownMenuSeparator />
          <DropdownMenuItem render={<Link href="/team" />}><UserRound /> Team & access</DropdownMenuItem>
          <DropdownMenuItem render={<Link href="/settings" />}><Settings /> Settings</DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={logout}><LogOut /> Sign out</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </header>
  );
}
