import { Suspense } from "react";
import { AppShell, ShellFallback } from "@/components/shell/app-shell";

// The authenticated app renders in the browser (session cookie + workspace in localStorage).

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={<ShellFallback />}>
      <AppShell>{children}</AppShell>
    </Suspense>
  );
}
