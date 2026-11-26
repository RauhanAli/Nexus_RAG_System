"use client";

import { use, useCallback, useEffect, useState } from "react";
import { browser } from "react-dom";
import { usePathname, useRouter } from "next/navigation";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { ApiError } from "@/lib/api";
import { SessionProvider, useMe } from "@/lib/session";
import { cn } from "@/lib/utils";
import { CommandPalette, useCommandShortcut } from "./command-palette";
import { NexusMark } from "./logo";
import { SidebarBody } from "./sidebar";
import { Topbar } from "./topbar";

const COLLAPSE_KEY = "nexus.sidebar.collapsed";

export function ShellFallback() {
  return (
    <div className="grid min-h-dvh place-items-center bg-shell">
      <div className="flex items-center gap-3 text-sm text-ink-2">
        <NexusMark className="size-8 animate-pulse" /> Loading workspace…
      </div>
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  // The session lives in an httpOnly cookie and the workspace selection in localStorage,
  // so the authenticated shell renders in the browser only.
  use(browser("The authenticated shell reads the session and workspace selection in the browser."));
  const router = useRouter();
  const me = useMe();

  useEffect(() => {
    if (me.error instanceof ApiError && me.error.status === 401) {
      router.replace(`/login?next=${encodeURIComponent(window.location.pathname + window.location.search)}`);
    }
  }, [me.error, router]);

  if (me.isPending || (me.error instanceof ApiError && me.error.status === 401)) return <ShellFallback />;
  if (me.error) {
    return (
      <div className="grid min-h-dvh place-items-center bg-shell p-6 text-center">
        <div>
          <div className="font-heading text-lg font-semibold text-ink">The NEXUS API is unreachable</div>
          <p className="mt-1 text-sm text-ink-2">{me.error.message}. Check that the backend is running, then reload.</p>
        </div>
      </div>
    );
  }
  if (!me.data.workspaces.length) {
    return <div className="grid min-h-dvh place-items-center text-ink-2">Your account is not a member of any workspace.</div>;
  }
  return (
    <SessionProvider me={me.data}>
      <Frame>{children}</Frame>
    </SessionProvider>
  );
}

function Frame({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(() => window.localStorage.getItem(COLLAPSE_KEY) === "1");
  const [mobileOpen, setMobileOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const toggle = useCallback(() => {
    setCollapsed((c) => {
      window.localStorage.setItem(COLLAPSE_KEY, c ? "0" : "1");
      return !c;
    });
  }, []);
  useCommandShortcut(setPaletteOpen);
  useEffect(() => setMobileOpen(false), [pathname]);

  return (
    <div className="min-h-dvh bg-shell">
      <a href="#main" className="sr-only z-50 rounded bg-teal px-3 py-2 text-shell focus:not-sr-only focus:fixed focus:top-2 focus:left-2">Skip to content</a>
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 hidden border-r border-line bg-shell-2 transition-[width] duration-200 lg:block",
          collapsed ? "w-[68px]" : "w-[248px]",
        )}
      >
        <SidebarBody collapsed={collapsed} onToggle={toggle} />
      </aside>
      <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
        <SheetContent side="left" className="w-[264px] bg-shell-2 p-0" showCloseButton={false}>
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <SidebarBody onNavigate={() => setMobileOpen(false)} />
        </SheetContent>
      </Sheet>
      <div className={cn("flex min-h-dvh flex-col transition-[padding] duration-200", collapsed ? "lg:pl-[68px]" : "lg:pl-[248px]")}>
        <Topbar onMenu={() => setMobileOpen(true)} onSearch={() => setPaletteOpen(true)} />
        <main id="main" className="mx-auto w-full max-w-[1480px] flex-1 px-4 py-6 md:px-6 lg:px-8">{children}</main>
      </div>
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
    </div>
  );
}
