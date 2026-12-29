#!/usr/bin/env bash
set -e
cd /home/me/Downloads/alpha-inventory
HOST="localhost"
PORT="8000"
URL="http://${HOST}:${PORT}/static/index.html"
if ! curl -sf "http://${HOST}:${PORT}/health" >/dev/null 2>&1; then
    docker compose up -d api || sudo docker compose up -d api
    for i in $(seq 1 15); do
        curl -sf "http://${HOST}:${PORT}/health" >/dev/null 2>&1 && break
        sleep 1
    done
fi
if command -v google-chrome >/dev/null 2>&1; then
    google-chrome --app="$URL" --window-size=1100,820 >/dev/null 2>&1 &
elif command -v chromium >/dev/null 2>&1; then
    chromium --app="$URL" --window-size=1100,820 >/dev/null 2>&1 &
elif command -v chromium-browser >/dev/null 2>&1; then
    chromium-browser --app="$URL" --window-size=1100,820 >/dev/null 2>&1 &
else
    xdg-open "$URL" >/dev/null 2>&1 &
fi
