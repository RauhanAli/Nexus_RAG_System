# NEXUS web app

The Next.js 16 frontend for NEXUS. See the [root README](../README.md) for the full project.

```bash
npm install
npm run dev          # http://localhost:3000 (expects the API on :8000, or set API_INTERNAL_URL)
npm run typecheck
npm run build        # standalone output, used by the Dockerfile
npm run test:e2e     # Playwright; PW_CHANNEL=chrome to use an installed Chrome
```

- `src/app/(app)/`: the authenticated pages, rendered in the browser inside the app shell
- `src/app/api/[...path]/route.ts`: the same-origin proxy to the FastAPI backend
- `src/components/shell/`: sidebar, topbar, command palette
- `src/components/nexus/`: shared UI (panels, charts, pipeline editor, evaluation widgets)
- `src/lib/`: API client, session and workspace context, formatting helpers
