#!/bin/bash
set -euo pipefail

# Wait for Qdrant to be ready
sleep 5

# Reindex KB if script exists
if [ -x ./scripts/reindex_kb.sh ]; then
  echo "Running KB reindex script..."
  ./scripts/reindex_kb.sh /app/knowledge_base || echo "KB reindex failed (continuing)."
else
  echo "KB reindex script not found; skipping."
fi

# Start the FastAPI app
exec uvicorn app:app --host 0.0.0.0 --port 8000
