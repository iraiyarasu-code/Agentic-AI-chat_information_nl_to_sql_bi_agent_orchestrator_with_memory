# Agentic Hostel Management System (HMS)

A full-stack, AI-assisted system that helps students and administrators interact with hostel information: ask natural-language questions, run safe BI/SQL queries on the HMS database, retrieve answers from a curated knowledge base (RAG), visualize results as charts, and preserve useful facts via semantic memory.

## What It Does (Teacher-Friendly)
- Conversational assistant: Students ask questions like "What are hostel fees for PG students?" and get answers.
- BI queries in plain English: "Show monthly occupancy by hostel type for 2024" → system generates a safe SQL SELECT against the HMS DB.
- Knowledge base (RAG): Fetches relevant passages from curated JSON docs (fees, hostel types, mess info, FAQs).
- Chart visualization: Auto-detects data shape and renders bar/line/pie charts.
- Memory: Stores facts and conversation context to improve future responses.

## Architecture Overview
- Frontend: React (Vite) with a simple UI for Chat and Query modes, charting via Chart.js.
- Backend: FastAPI (Python) orchestrates intents (KB, BI/SQL, RAG, info), manages memory, and calls the LLM.
- LLM: Ollama (local HTTP API) provides text generation (default `llama3.1`).
- Vector DB: Qdrant stores KB passages and user semantic memory (embeddings via SentenceTransformers).
- Relational DB: MSSQL houses HMS operational data (accessed via SQLAlchemy + pyodbc).

## How It Works (Flow)
1. User asks a question from the frontend.
2. Backend classifies intent: KB lookup, BI/SQL, RAG answer, or informational.
3. For BI/SQL: Prompts LLM with schema pretext to produce a safe `SELECT` query, verifies it, executes via SQLAlchemy, and returns tabular results.
4. For KB/RAG: Embeds query, retrieves top passages from Qdrant, builds a context prompt, and synthesizes an answer.
5. Response and any useful facts are added to memory; frontend renders text and optional charts.

## Key Files
- Backend entry: [backend/app.py](backend/app.py)
- Orchestration: [backend/orchestrator.py](backend/orchestrator.py)
- LLM client: [backend/ollama_client.py](backend/ollama_client.py)
- NL→SQL agent: [backend/nl_agent.py](backend/nl_agent.py)
- RAG / KB: [backend/kb_rag.py](backend/kb_rag.py)
- Memory: [backend/memory.py](backend/memory.py)
- Frontend: [frontend/src/App.jsx](frontend/src/App.jsx), [frontend/src/Chat.jsx](frontend/src/Chat.jsx), [frontend/src/ChartView.jsx](frontend/src/ChartView.jsx)
- Knowledge base: [backend/knowledge_base](backend/knowledge_base)

## Setup & Run
Prerequisites:
- Docker Desktop (Windows)
- Ollama running on the host with a model pulled (e.g., `llama3.1`).

Environment (edit [backend/.env](backend/.env)):
- `DB_HOST` / `DB_NAME` / `DB_USER` / `DB_PASSWORD` → MSSQL credentials
- `OLLAMA_BASE_URL` → e.g., `http://host.docker.internal:11434`
- `OLLAMA_MODEL` → e.g., `llama3.1`
- `QDRANT_HOST`, `QDRANT_PORT` → vector DB service

Compose:
```bash
# From the project root
docker compose up -d
# Frontend on http://localhost:3001, backend on http://localhost:8000
# Health check
curl http://localhost:8000/health
```

Quick Demo:
- Query: "Show occupancy by hostel type for 2024" → BI path, SQL generated, chart rendered.
- Chat: "What is the mess timing on weekends?" → KB path, answer from curated docs.

## Troubleshooting
- Ollama connectivity: Use `http://host.docker.internal:11434` from containers; verify `/api/tags` responds.
- MSSQL login timeout: Ensure port (usually 1433) is open; confirm instance/port; allow TCP/IP; firewall rules; VPN/route reachable from Docker.
- ODBC driver: Backend image installs `ODBC Driver 18 for SQL Server`.

## Roadmap
- Multi-tenant session management and analytics.
- Admin tools for KB curation and reindexing.
- Advanced chart types and report exports.
- Role-based data access for BI queries.
- Enable support for additional LLM providers; model switching via env.
- Planned: "Enable GPT-5.2-Codex for all clients" (documented as a future capability; current stack uses Ollama with `llama3.1`).

## Ethics & Safety
- SQL generation restricted to `SELECT` only; no mutations.
- Sources shown for KB answers; avoids hallucination by retrieving context.
- Privacy: No personal data stored beyond session-scoped memory unless configured.
