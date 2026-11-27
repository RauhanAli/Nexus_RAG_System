#!/usr/bin/env bash
# Starts the local API + Cloudflare tunnel, then points the Vercel site at the new tunnel URL.
# Usage: deploy/local/start-demo.sh
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
FRONTEND="$HERE/../../frontend"
cd "$HERE"

[ -f .env.demo ] || { echo "Missing deploy/local/.env.demo (DATABASE_URL, JWT_SECRET, ...)"; exit 1; }

echo "Starting API and tunnel..."
docker compose up -d --build

echo -n "Waiting for the tunnel URL"
URL=""
for _ in $(seq 1 60); do
  URL=$(docker compose logs tunnel 2>/dev/null | grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' | tail -1 || true)
  [ -n "$URL" ] && break
  echo -n "."; sleep 2
done
echo
[ -n "$URL" ] || { echo "No tunnel URL found. Check: docker compose logs tunnel"; exit 1; }

echo -n "Waiting for $URL to respond"
for _ in $(seq 1 60); do
  curl -sf "$URL/api/health" >/dev/null && break
  echo -n "."; sleep 2
done
echo

CURRENT=$(cat .last-url 2>/dev/null || true)
if [ "$URL" != "$CURRENT" ]; then
  echo "Pointing Vercel at $URL and redeploying the web app..."
  cd "$FRONTEND"
  npx -y vercel@latest env update API_INTERNAL_URL production --value "$URL" --yes >/dev/null
  npx -y vercel@latest deploy --prod --yes >/dev/null
  echo "$URL" > "$HERE/.last-url"
fi

echo
echo "NEXUS is live: https://nexus-rag-three.vercel.app"
echo "API tunnel:    $URL"
echo "Stop with:     deploy/local/stop-demo.sh"
