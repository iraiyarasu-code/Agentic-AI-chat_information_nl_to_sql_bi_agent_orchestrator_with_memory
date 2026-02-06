import os
import uuid
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from orchestrator import orchestrate_message
from memory import get_conversation_summary, clear_conversation
from ollama_client import get_ollama_client
from nl_agent import generate_sql_and_run

# Load environment variables
load_dotenv()

app = FastAPI(title="Agentic HMS", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class QueryRequest(BaseModel):
    question: str


class ChatRequest(BaseModel):
    message: str
    debug: Optional[bool] = False
    session_id: Optional[str] = None


@app.post("/api/query")
def api_query(req: QueryRequest):
    question = (req.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty")
    # Direct BI/SQL endpoint
    res = generate_sql_and_run(question)
    return res


@app.post("/api/chat")
def api_chat(req: ChatRequest):
    message = (req.message or "").strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    session_id = req.session_id or str(uuid.uuid4())
    debug = bool(req.debug)

    res = orchestrate_message(message, session_id=session_id, debug=debug)
    res["session_id"] = session_id
    return res


@app.get("/api/session/{session_id}")
def api_get_session(session_id: str):
    summary = get_conversation_summary(session_id)
    return {"session_id": session_id, "summary": summary}


@app.delete("/api/session/{session_id}")
def api_delete_session(session_id: str):
    ok = clear_conversation(session_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"session_id": session_id, "cleared": True}


@app.post("/api/session/new")
def api_new_session():
    sid = str(uuid.uuid4())
    return {"session_id": sid}


@app.get("/")
def api_root():
    return {"status": "ok", "version": "2.0.0", "features": ["ollama", "memory", "bi", "rag"]}


@app.get("/health")
def api_health():
    client = get_ollama_client()
    ok = client.health_check()
    return {
        "status": "healthy" if ok else "degraded",
        "ollama": "connected" if ok else "disconnected",
    }


@app.get("/api/models")
def api_models():
    client = get_ollama_client()
    models = client.list_models()
    return {"models": models}
