#!/usr/bin/env bash
# Stops the local API and tunnel. The Vercel site will show "API unreachable" until the next start.
cd "$(dirname "$0")" && docker compose down
