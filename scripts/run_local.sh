#!/usr/bin/env bash
# Run every local Ollama model through the suite (resumes where it left off).
set -euo pipefail
cd "$(dirname "$0")/.."
MODELS=${MODELS:-"qwen2.5:7b llama3.1:8b mistral:7b granite3.3:8b gemma3:4b phi4-mini qwen2.5:3b llama3.2:3b qwen3:4b deepseek-r1:7b"}
for m in $MODELS; do
  .venv/bin/python run_eval.py --model "$m"
done
