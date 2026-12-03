#!/usr/bin/env bash
# Start (or stop) the whole SmartFit backend on a Mac or Linux PC, without Docker.
#
#   cd backend
#   ./run_local.sh           # all 8 services in the background (logs in data/logs/)
#   ./run_local.sh --stop    # stop them again
#
# Same services and ports as run_local.ps1 (Windows). Uses backend/.venv and the repo-root .env.
# A service that stops is started again after 3 s (as on Windows).
set -u
cd "$(dirname "$0")"
BACKEND="$(pwd)"
PY="$BACKEND/.venv/bin/python"
LOGS="$BACKEND/data/logs"
PIDS="$LOGS/pids"

if [ "${1:-}" = "--stop" ]; then
  if [ -f "$PIDS" ]; then
    while read -r pid; do kill "$pid" 2>/dev/null; done < "$PIDS"   # the restart loops first
    rm -f "$PIDS"
  fi
  pkill -f "uvicorn .* --port 800[0-7]" 2>/dev/null
  echo "SmartFit backend stopped."
  exit 0
fi

[ -x "$PY" ] || { echo "Missing $PY. Create it first: python3.11 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt"; exit 1; }
mkdir -p "$LOGS"
: > "$PIDS"

# the services find each other on this computer
export CV_ANALYSIS_URL=http://127.0.0.1:8001 RECOMMENDATION_URL=http://127.0.0.1:8002 SCRAPER_URL=http://127.0.0.1:8003
export CHAT_ORCHESTRATOR_URL=http://127.0.0.1:8004 TRYON_URL=http://127.0.0.1:8005 HAIRSTYLE_URL=http://127.0.0.1:8006
export SCORING_URL=http://127.0.0.1:8007

start() {  # module port
  (
    while true; do
      "$PY" -m uvicorn "$1" --host 0.0.0.0 --port "$2" >> "$LOGS/$2.log" 2>&1
      echo "$(date) service on port $2 stopped; restarting in 3 s" >> "$LOGS/$2.log"
      sleep 3
    done
  ) &
  echo $! >> "$PIDS"
  echo "started $1 on http://localhost:$2"
}

start gateway.main:app                    8000
start services.cv_analysis.main:app       8001
start services.recommendation.main:app    8002
start services.scraper.main:app           8003
start services.chat_orchestrator.main:app 8004
start services.tryon.main:app             8005
start services.hairstyle.main:app         8006
start services.scoring.main:app           8007
echo "Recommendations need ~1 minute to load FashionCLIP on first start. Logs: $LOGS. Stop with: ./run_local.sh --stop"
