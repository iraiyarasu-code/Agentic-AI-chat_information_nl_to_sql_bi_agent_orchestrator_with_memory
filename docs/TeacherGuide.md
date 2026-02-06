# Teacher Guide: Agentic Hostel Management System (HMS)

## Purpose
Demonstrate an AI-assisted information system for hostels that combines conversational UX, safe BI/SQL querying, a curated knowledge base (RAG), and automatic chart visualization.

## Learning Objectives
- Show how natural language can route to structured SQL queries safely.
- Illustrate retrieval-augmented generation with a vector database.
- Understand full-stack integration: React frontend + FastAPI backend + Qdrant + MSSQL + Ollama.

## System Components (Brief)
- Frontend (React/Vite): Two modes — Query (BI) and Chat (KB/RAG).
- Backend (FastAPI): Orchestrates intent detection, SQL agent, RAG, and memory.
- LLM (Ollama): Text generation for prompts; default model `llama3.1`.
- Vector DB (Qdrant): Stores KB passages and semantic user memory.
- Relational DB (MSSQL): Operational HMS data; read-only `SELECT` access.

## Demo Script (5–7 minutes)
1. Open frontend (http://localhost:3001). Point out Chat vs Query tabs.
2. KB example: Ask "What are hostel fees for PG students?" and show sourced answer.
3. BI example: Ask "Show monthly occupancy by hostel type for 2024".
   - Explain prompt→SQL generation (SELECT-only), execution, and chart rendering.
4. Memory note: Ask a follow-up referencing prior facts; mention semantic memory aiding context.
5. Architecture slide: Highlight interactions among components (LLM, Qdrant, MSSQL).

## Discussion Points
- Why restrict SQL to `SELECT`? Safety and integrity.
- RAG prevents hallucination by grounding answers in KB.
- Embeddings and cosine similarity in Qdrant.
- Trade-offs: local LLM vs cloud; latency vs privacy.

## Setup Summary
- Ensure Ollama is running and reachable at `http://host.docker.internal:11434`.
- Validate MSSQL credentials in `backend/.env` (host, db, user, password).
- Start services: `docker compose up -d`.
- Health check: `GET http://localhost:8000/health`.

## Limitations & Future Work
- Current model via Ollama; cloud LLMs require additional configuration.
- BI path depends on accurate schema pretext.
- Planned feature: "Enable GPT-5.2-Codex for all clients" (future capability; not enabled in current stack).

## Assessment Ideas
- Short assignment: Add a new KB document and reindex; demonstrate impact.
- Exercise: Create a BI query that renders a line chart; explain SQL.
- Reflection: Compare RAG vs. direct generation outcomes.
