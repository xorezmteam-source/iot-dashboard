#!/usr/bin/env bash
export OLLAMA_API_BASE=http://127.0.0.1:11434
exec /home/xorezm/aider-ai/.venv/bin/aider \
  --model ollama_chat/qwen2.5-coder:3b \
  --edit-format whole \
  --map-tokens 0 \
  --no-analytics \
  --disable-playwright \
  --no-detect-urls \
  app.py mqtt_client.py templates/index.html "$@"
