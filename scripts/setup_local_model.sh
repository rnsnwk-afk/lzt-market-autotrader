#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd "$(dirname "$0")/.." && pwd)"
install_dir="$project_dir/.local_ai"
model_dir="$install_dir/models"
archive="$install_dir/llama-b12020-bin-ubuntu-arm64.tar.gz"
model_file="$model_dir/Qwen3-0.6B-Q4_0.gguf"
mkdir -p "$model_dir" "$install_dir/prebuilt"
if [ ! -s "$archive" ]; then
  curl -fL --retry 3 -C - --silent --show-error \
    'https://github.com/ggml-org/llama.cpp/releases/download/b12020/llama-b12020-bin-ubuntu-arm64.tar.gz' \
    -o "$archive"
fi
printf '%s  %s\n' '6cc95b52eb408b881df43242854a39a97f73cbaeb23337fef6cebe7a679b8125' "$archive" | sha256sum -c -
if [ ! -x "$install_dir/prebuilt/llama-b12020/llama-server" ]; then
  tar -xzf "$archive" -C "$install_dir/prebuilt"
fi
if [ ! -s "$model_file" ]; then
  curl -fL --retry 3 -C - --silent --show-error \
    'https://huggingface.co/ggml-org/Qwen3-0.6B-GGUF/resolve/main/Qwen3-0.6B-Q4_0.gguf' \
    -o "$model_file"
fi
printf '%s  %s\n' 'da2572f16c06133561ce56accaa822216f2391ef4d37fba427801cd6736417d4' "$model_file" | sha256sum -c -
printf 'Ready. Run: %s/scripts/start_local_model.sh\n' "$project_dir"
