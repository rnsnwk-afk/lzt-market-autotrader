#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project_dir"
model_pid=''
if ! curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:9931/health >/dev/null 2>&1; then
  umask 077
  ./scripts/start_local_model.sh > .local_ai/llama.log 2>&1 &
  model_pid=$!
  for attempt in $(seq 1 30); do
    if curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:9931/health >/dev/null 2>&1; then break; fi
    sleep 1
  done
  if ! curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:9931/health >/dev/null 2>&1; then
    echo 'Local model failed to start.' >&2
    kill "$model_pid" 2>/dev/null || true
    exit 1
  fi
fi
cleanup() {
  if [ -n "$model_pid" ]; then
    kill "$model_pid" 2>/dev/null || true
    wait "$model_pid" 2>/dev/null || true
  fi
}
trap cleanup EXIT
./.venv/bin/python trader.py "${1:-run}"
