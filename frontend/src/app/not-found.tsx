import Link from "next/link";

export default function NotFound() {
  return (
    <div className="grid min-h-dvh place-items-center bg-shell p-6 text-center">
      <div>
        <div className="font-mono text-[12px] text-ink-3">404</div>
        <h1 className="mt-2 font-heading text-2xl font-semibold text-ink">Page not found</h1>
        <p className="mt-1.5 text-sm text-ink-2">It may have moved, or it belongs to a workspace you cannot access.</p>
        <Link href="/overview" className="mt-5 inline-block rounded-md bg-teal px-3 py-1.5 text-sm font-medium text-shell">Back to overview</Link>
      </div>
    </div>
  );
}
