"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useMemo, useState } from "react";
import { api, getWorkspaceId, setWorkspaceId } from "@/lib/api";
import { atLeast } from "@/lib/format";

export type WorkspaceRef = { id: string; name: string; slug: string; role: string; is_demo: boolean };
export type Me = { id: string; email: string; name: string; is_demo: boolean; workspaces: WorkspaceRef[] };

type Ctx = {
  me: Me;
  workspace: WorkspaceRef;
  role: string;
  can: (min: "viewer" | "member" | "admin" | "owner") => boolean;
  switchWorkspace: (id: string) => void;
};

const SessionCtx = createContext<Ctx | null>(null);

export function useMe() {
  return useQuery<Me>({ queryKey: ["me"], queryFn: () => api("/auth/me", { workspace: false }), staleTime: 60_000 });
}

export function SessionProvider({ me, children }: { me: Me; children: React.ReactNode }) {
  const qc = useQueryClient();
  const [wsId, setWsId] = useState(() => getWorkspaceId());
  const workspace = me.workspaces.find((w) => w.id === wsId) ?? me.workspaces[0];
  if (workspace && getWorkspaceId() !== workspace.id) setWorkspaceId(workspace.id);

  const switchWorkspace = useCallback(
    (id: string) => {
      setWorkspaceId(id);
      qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" });
      setWsId(id);
      qc.invalidateQueries({ queryKey: ["me"] });
      // Detail pages belong to the previous workspace; land on its overview instead.
      if (!window.location.pathname.startsWith("/overview")) window.history.pushState(null, "", "/overview");
    },
    [qc],
  );
  const value = useMemo(
    () => ({ me, workspace, role: workspace.role, can: (m: any) => atLeast(workspace.role, m), switchWorkspace }),
    [me, workspace, switchWorkspace],
  );
  return <SessionCtx.Provider value={value}>{children}</SessionCtx.Provider>;
}

export function useSession(): Ctx {
  const v = useContext(SessionCtx);
  if (!v) throw new Error("useSession outside SessionProvider");
  return v;
}

/** Workspace-scoped query key helper: data never leaks across workspace switches. */
export function wsKey(...parts: unknown[]) {
  return [getWorkspaceId(), ...parts];
}
