#!/bin/bash
set -euo pipefail

KB_FOLDER=${1:-/app/knowledge_base}

echo "[reindex_kb] Starting ingestion for KB folder: ${KB_FOLDER}"
python3 -c "from kb_rag import ingest_kb_folder; ingest_kb_folder('${KB_FOLDER}')" && \
  echo "[reindex_kb] KB ingestion completed." || \
  echo "[reindex_kb] KB ingestion failed."
