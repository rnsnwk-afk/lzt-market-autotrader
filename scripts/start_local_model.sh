#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd "$(dirname "$0")/.." && pwd)"
exec "$project_dir/.local_ai/prebuilt/llama-b12020/llama-server" \
  -m "$project_dir/.local_ai/models/Qwen3-0.6B-Q4_0.gguf" \
  -c 1024 -t 4 --host 127.0.0.1 --port 9931
