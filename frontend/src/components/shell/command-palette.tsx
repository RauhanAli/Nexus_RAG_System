"use client";

import { useQuery } from "@tanstack/react-query";
import { FileText, Search, Workflow } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { CommandDialog, Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList, CommandShortcut } from "@/components/ui/command";
import { api } from "@/lib/api";
import { wsKey } from "@/lib/session";
import { NAV } from "./nav";

export function useCommandShortcut(setOpen: (fn: (o: boolean) => boolean) => void) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((o) => !o);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [setOpen]);
}

export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const router = useRouter();
  const [q, setQ] = useState("");
  const docs = useQuery({
    queryKey: wsKey("palette-docs", q),
    queryFn: () => api(`/documents?page_size=8&q=${encodeURIComponent(q)}`),
    enabled: open && q.trim().length >= 2,
  });
  const pipelines = useQuery({ queryKey: wsKey("pipelines"), queryFn: () => api("/pipelines"), enabled: open });

  function go(href: string) {
    onOpenChange(false);
    setQ("");
    router.push(href);
  }

  return (
    <CommandDialog open={open} onOpenChange={onOpenChange} title="Search NEXUS" description="Jump to a page or document, or ask the knowledge base">
      <Command shouldFilter={false}>
        <CommandInput placeholder="Search pages, documents, or ask a question…" value={q} onValueChange={setQ} />
        <CommandList>
          <CommandEmpty>No matches.</CommandEmpty>
          {q.trim().length > 2 && (
            <CommandGroup heading="Ask the knowledge base">
              <CommandItem onSelect={() => go(`/search?q=${encodeURIComponent(q.trim())}`)}>
                <Search className="text-teal" /> <span className="truncate">“{q.trim()}”</span>
                <CommandShortcut>↵</CommandShortcut>
              </CommandItem>
            </CommandGroup>
          )}
          {(docs.data?.data?.length ?? 0) > 0 && (
            <CommandGroup heading="Documents">
              {docs.data.data.map((d: any) => (
                <CommandItem key={d.id} onSelect={() => go(`/documents/${d.id}`)}>
                  <FileText /> <span className="truncate">{d.title}</span>
                  <CommandShortcut className="font-mono">{d.source_type}</CommandShortcut>
                </CommandItem>
              ))}
            </CommandGroup>
          )}
          <CommandGroup heading="Pages">
            {NAV.flatMap((s) => s.items)
              .filter((i) => !q || i.label.toLowerCase().includes(q.toLowerCase()))
              .map((i) => (
                <CommandItem key={i.href} onSelect={() => go(i.href)}>
                  <i.icon /> {i.label}
                </CommandItem>
              ))}
          </CommandGroup>
          {(pipelines.data?.data ?? []).filter((p: any) => !q || p.name.toLowerCase().includes(q.toLowerCase())).length > 0 && (
            <CommandGroup heading="Pipelines">
              {(pipelines.data?.data ?? [])
                .filter((p: any) => !q || p.name.toLowerCase().includes(q.toLowerCase()))
                .map((p: any) => (
                  <CommandItem key={p.id} onSelect={() => go(`/pipelines/${p.id}`)}>
                    <Workflow /> <span className="truncate">{p.name}</span>
                  </CommandItem>
                ))}
            </CommandGroup>
          )}
        </CommandList>
      </Command>
    </CommandDialog>
  );
}
