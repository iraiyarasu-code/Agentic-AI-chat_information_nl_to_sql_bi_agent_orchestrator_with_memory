import os
import re
import time
import hashlib
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from qdrant_client.models import Distance, VectorParams, Filter, FieldCondition, MatchValue, PointStruct

# Import from kb_rag: embed_texts and a qdrant accessor
from kb_rag import embed_texts
from kb_rag import _get_qdrant_client as qdrant  # alias to satisfy import requirement

# --- Environment ---
_QDRANT_USER_MEMORY_COLLECTION = os.getenv("QDRANT_USER_MEMORY_COLLECTION", "user_memory")
_EMBED_DIM = int(os.getenv("EMBED_DIM", "384"))
_CONVERSATION_WINDOW = int(os.getenv("CONVERSATION_WINDOW", "10"))

# --- Conversation History Store ---
_CONVERSATION_STORE: Dict[str, deque] = {}


class ConversationMessage:
    def __init__(self, role: str, content: str, metadata: Optional[Dict[str, Any]] = None):
        self.role = role
        self.content = content
        self.metadata = metadata or {}
        self.timestamp = int(time.time())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "role": self.role,
            "content": self.content,
            "metadata": self.metadata,
            "timestamp": self.timestamp,
        }


# --- PART A: Conversation History ---

def add_to_conversation(session_id: str, role: str, content: str, metadata: Optional[Dict[str, Any]] = None) -> None:
    if session_id not in _CONVERSATION_STORE:
        _CONVERSATION_STORE[session_id] = deque(maxlen=_CONVERSATION_WINDOW * 2)
    _CONVERSATION_STORE[session_id].append(ConversationMessage(role=role, content=content, metadata=metadata))


def get_conversation_history(session_id: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    dq = _CONVERSATION_STORE.get(session_id)
    if not dq:
        return []
    items = list(dq)
    if limit is not None and limit > 0:
        items = items[-limit:]
    return [m.to_dict() for m in items]


def format_conversation_for_prompt(session_id: str, limit: int = 6) -> str:
    hist = get_conversation_history(session_id, limit=limit)
    if not hist:
        return ""
    lines: List[str] = ["Previous conversation:"]
    for m in hist:
        role = m.get("role", "User")
        content = str(m.get("content", ""))[:500]
        if role.lower() == "assistant":
            lines.append(f"Assistant: {content}")
        else:
            lines.append(f"User: {content}")
    return "\n".join(lines)


def clear_conversation(session_id: str) -> bool:
    if session_id in _CONVERSATION_STORE:
        del _CONVERSATION_STORE[session_id]
        return True
    return False


def get_conversation_summary(session_id: str) -> Dict[str, Any]:
    dq = _CONVERSATION_STORE.get(session_id)
    if not dq:
        return {
            "exists": False,
            "total_messages": 0,
            "user_messages": 0,
            "assistant_messages": 0,
            "oldest_timestamp": None,
            "newest_timestamp": None,
        }
    msgs = list(dq)
    total = len(msgs)
    user_msgs = sum(1 for m in msgs if getattr(m, "role", "user").lower() != "assistant")
    assistant_msgs = total - user_msgs
    oldest_ts = msgs[0].timestamp if msgs else None
    newest_ts = msgs[-1].timestamp if msgs else None
    return {
        "exists": True,
        "total_messages": total,
        "user_messages": user_msgs,
        "assistant_messages": assistant_msgs,
        "oldest_timestamp": oldest_ts,
        "newest_timestamp": newest_ts,
    }


# --- PART B: Semantic Memory (Qdrant) ---

def create_user_memory_collection_if_missing(vector_size: int) -> None:
    client = qdrant()
    try:
        client.get_collection(_QDRANT_USER_MEMORY_COLLECTION)
        return
    except Exception:
        pass
    client.create_collection(
        collection_name=_QDRANT_USER_MEMORY_COLLECTION,
        vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
    )


def _make_id(session_id: str, text: str, ts: int) -> int:
    base = f"{session_id}:{ts}:{text}"
    h = hashlib.sha1(base.encode("utf-8")).hexdigest()[:15]
    return int(h, 16)


_BLOCK_RE = re.compile(r"\bblock[s]?\s*(?:no|id|number|#|is|:)?\s*([0-9]{1,4})\b", re.IGNORECASE)
_ROLL_RE = re.compile(r"\broll(?:\s*no|no)?\s*(?:[:#]|\s)?\s*([A-Za-z0-9\-]+)\b", re.IGNORECASE)
_ALLERGY_RE = re.compile(r"\ballerg(?:y|ic|ic to)\s*(?:to)?\s*([a-zA-Z0-9 ,&\-]+)", re.IGNORECASE)
_ROOM_RE = re.compile(r"\broom\s*(?:no|number|#)?\s*([A-Za-z0-9\-]+)\b", re.IGNORECASE)


def _extract_facts(text: str) -> Dict[str, str]:
    s = str(text)
    facts: Dict[str, str] = {}
    m = _BLOCK_RE.search(s)
    if m:
        facts["block"] = m.group(1)
    m = _ROLL_RE.search(s)
    if m:
        facts["rollno"] = m.group(1)
    m = _ALLERGY_RE.search(s)
    if m:
        facts["allergy"] = m.group(1).strip()
    m = _ROOM_RE.search(s)
    if m:
        facts["room"] = m.group(1)
    return facts


def add_semantic_memory(session_id: str, text: str, metadata: Optional[Dict[str, Any]] = None) -> int:
    ts = int(time.time())
    create_user_memory_collection_if_missing(vector_size=_EMBED_DIM)
    try:
        vectors = embed_texts([text])
        vec = vectors[0]
    except Exception:
        vec = [0.0] * _EMBED_DIM

    facts = _extract_facts(text)
    pid = _make_id(session_id, text, ts)

    payload: Dict[str, Any] = {
        "session_id": session_id,
        "text": text,
        "metadata": metadata or {},
        "timestamp": ts,
        "facts": facts,
    }

    client = qdrant()
    try:
        client.upsert(collection_name=_QDRANT_USER_MEMORY_COLLECTION, points=[PointStruct(id=pid, vector=vec, payload=payload)])
    except Exception:
        # Best-effort; ignore errors
        pass
    return pid


def retrieve_semantic_memory(session_id: str, query: str, k: int = 5, score_threshold: float = 0.3) -> List[Dict[str, Any]]:
    try:
        qvec = embed_texts([query])[0]
    except Exception:
        qvec = [0.0] * _EMBED_DIM

    client = qdrant()
    try:
        res = client.search(
            collection_name=_QDRANT_USER_MEMORY_COLLECTION,
            query_vector=qvec,
            limit=k,
            with_payload=True,
            filter=Filter(must=[FieldCondition(key="session_id", match=MatchValue(value=session_id))]),
        )
        out: List[Dict[str, Any]] = []
        for sp in res:
            score = getattr(sp, "score", None)
            if score is not None and score < score_threshold:
                continue
            payload = getattr(sp, "payload", {}) or {}
            out.append({
                "id": getattr(sp, "id", None),
                "score": score,
                "text": payload.get("text"),
                "metadata": payload.get("metadata"),
                "timestamp": payload.get("timestamp"),
                "facts": payload.get("facts", {}),
            })
        return out
    except Exception:
        return []


# --- PART C: Combined Context ---

def build_memory_context_string(session_id: str, query: str) -> str:
    parts: List[str] = []

    # Conversation
    conv = format_conversation_for_prompt(session_id=session_id, limit=_CONVERSATION_WINDOW)
    if conv:
        parts.append(conv)

    # Semantic memory
    hits = retrieve_semantic_memory(session_id=session_id, query=query, k=5)
    if hits:
        parts.append("Semantic memory:")
        for h in hits:
            txt = str(h.get("text", ""))[:500]
            facts = h.get("facts", {})
            parts.append(f"- {txt}")
            if facts:
                parts.append(f"  facts: {facts}")

    return "\n".join(parts)


# --- PART D: Backward Compatibility Aliases ---
retrieve_memory = retrieve_semantic_memory
add_memory = add_semantic_memory
add_chat_message = add_to_conversation
get_recent_chat_history = get_conversation_history
format_chat_history_for_prompt = format_conversation_for_prompt
