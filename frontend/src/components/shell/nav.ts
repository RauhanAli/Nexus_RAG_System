import {
  Activity, BookOpenText, Boxes, FlaskConical, Gauge, Library, Search, Settings, ShieldCheck, Workflow,
} from "lucide-react";

export type NavItem = { href: string; label: string; icon: any; min?: "viewer" | "member" | "admin" | "owner" };
export const NAV: { section: string; items: NavItem[] }[] = [
  {
    section: "Workspace",
    items: [
      { href: "/overview", label: "Overview", icon: Gauge },
      { href: "/sources", label: "Knowledge Sources", icon: Boxes },
      { href: "/documents", label: "Documents", icon: Library },
      { href: "/search", label: "Search Playground", icon: Search },
    ],
  },
  {
    section: "Intelligence",
    items: [
      { href: "/pipelines", label: "Retrieval Pipelines", icon: Workflow },
      { href: "/evaluation", label: "Evaluation", icon: BookOpenText },
      { href: "/experiments", label: "Experiments", icon: FlaskConical },
      { href: "/observability", label: "Observability", icon: Activity },
    ],
  },
  {
    section: "Administration",
    items: [
      { href: "/team", label: "Team & Access", icon: ShieldCheck },
      { href: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

const LABELS: Record<string, string> = {
  overview: "Overview", sources: "Knowledge Sources", documents: "Documents", search: "Search Playground",
  pipelines: "Retrieval Pipelines", evaluation: "Evaluation", experiments: "Experiments", observability: "Observability",
  team: "Team & Access", settings: "Settings", runs: "Runs", compare: "Compare runs", datasets: "Datasets",
  traces: "Traces", new: "New",
};
const SECTION_OF: Record<string, string> = Object.fromEntries(
  NAV.flatMap((s) => s.items.map((i) => [i.href.slice(1), s.section])),
);

/** Breadcrumbs derived from the path; ids render as short mono fragments. */
export function crumbs(pathname: string): { label: string; href?: string; mono?: boolean }[] {
  const parts = pathname.split("/").filter(Boolean);
  if (!parts.length) return [];
  const out: { label: string; href?: string; mono?: boolean }[] = [{ label: SECTION_OF[parts[0]] ?? "Workspace" }];
  let acc = "";
  parts.forEach((p, i) => {
    acc += "/" + p;
    const isId = /^[0-9a-f-]{16,}$/i.test(p);
    // Intermediate collection segments without their own page link to the parent.
    const linkable = i < parts.length - 1 && !["runs", "traces", "datasets"].includes(p);
    out.push({ label: isId ? p.slice(0, 8) : LABELS[p] ?? p, href: linkable ? acc : undefined, mono: isId });
  });
  return out;
}

export function pageTitle(pathname: string): string {
  const first = pathname.split("/").filter(Boolean)[0];
  return LABELS[first] ?? "NEXUS";
}
