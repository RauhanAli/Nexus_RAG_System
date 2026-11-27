# Live demo hosting

The web app runs on Vercel (`frontend/`, project `nexus-rag`). The API and its Postgres run on this
machine and are exposed through a free Cloudflare quick tunnel.

- Start: `deploy/local/start-demo.sh` (starts Postgres, API and tunnel, then points Vercel at the new tunnel URL and redeploys if the URL changed)
- Stop: `deploy/local/stop-demo.sh`
- Needs `deploy/local/.env.demo` (gitignored) with `JWT_SECRET`, `COOKIE_SECURE=true`, `DEMO_MODE=true`
- The first start seeds the Meridian demo workspace (about 3 minutes). The data persists in a Docker volume.
- A quick-tunnel URL changes whenever the tunnel container restarts, so rerun `start-demo.sh` after a reboot.
