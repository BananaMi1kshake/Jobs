#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if command -v brew >/dev/null; then export PATH="$(brew --prefix node@24)/bin:$PATH"; fi
(cd frontend && npm ci && npm run build)
cd backend
if [ ! -x .venv/bin/python ]; then python3.12 -m venv .venv; fi
source .venv/bin/activate
python -m pip install -r requirements.txt
alembic upgrade head
python workflow.py
if [ "${1:-}" = "--dashboard" ]; then
  uvicorn api:app &
  api_pid=$!
  trap 'kill "$api_pid" 2>/dev/null || true' EXIT
  python - <<'PY'
import time, urllib.request
for _ in range(50):
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/openapi.json",timeout=2) as response:
            if b"GameCareer" in response.read():
                break
    except OSError:
        pass
    time.sleep(.2)
else:
    raise SystemExit("API failed to start. Check port 8000.")
PY
  kill -0 "$api_pid"
  cd ../frontend
  npm run dev
fi
