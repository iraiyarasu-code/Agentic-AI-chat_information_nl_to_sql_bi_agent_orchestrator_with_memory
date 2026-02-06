import os
import re
import json
from typing import Dict, Any, Optional, List

from dotenv import load_dotenv

from ollama_client import get_ollama_client
from nl_agent import generate_sql_and_run, SCHEMA_TEXT
from kb_rag import retrieve_top_k
from memory import (
    add_to_conversation,
    get_conversation_history,
    format_conversation_for_prompt,
    build_memory_context_string,
    add_semantic_memory,
    retrieve_semantic_memory,
    retrieve_memory,
    add_memory,
)

# Initialize env and client
load_dotenv()
ollama_client = get_ollama_client()

# --- SECTION 1: Knowledge Base Loading ---
KB_PATH = os.path.join(os.path.dirname(__file__), "knowledge_base")


def load_kb() -> Dict[str, Any]:
    kb: Dict[str, Any] = {}
    files = {
        "hostel_types": "hostel_types.json",
        "fees": "fees.json",
        "mess_info": "mess_info.json",
        "faq": "faq.json",
    }
    for key, fname in files.items():
        fpath = os.path.join(KB_PATH, fname)
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                kb[key] = json.load(f)
        except Exception:
            kb[key] = {}
    return kb


KNOWLEDGE_BASE = load_kb()

# --- SECTION 2: Intent Detection ---
BI_KEYWORDS = {
    "show", "list", "count", "total", "per", "by", "how many",
    "available", "vacant", "occupied", "seats", "rooms", "bookings",
    "pending", "fees", "payment", "availability", "seat", "block",
    "vacancy", "students"
}
PATTERN = re.compile(
    r"\b(block|seat|room|student|gender|fees|booking|date|month|year|vacant|available)\b",
    re.IGNORECASE,
)


def looks_like_data_question(text: str) -> bool:
    s = (text or "").lower()
    if "how many" in s or "count" in s:
        return True
    hits = sum(1 for kw in BI_KEYWORDS if kw in s)
    return hits >= 1 and PATTERN.search(s) is not None


# --- SECTION 3: KB Lookup ---

_HOSTEL_TYPE_KWS = {"single", "double", "triple", "quad", "ac", "attached", "non-ac", "shared"}
_FEE_KWS = {"fee", "fees", "payment", "deposit"}
_MESS_KWS = {"mess", "food", "breakfast", "lunch", "dinner", "menu"}
_RULE_KWS = {"rule", "timing", "time", "contact", "warden", "visit", "laundry", "gate"}


def kb_lookup_struct(question: str) -> Optional[Dict[str, Any]]:
    s = (question or "").lower()
    if any(k in s for k in _HOSTEL_TYPE_KWS):
        return {"kb_key": "hostel_types", "content": KNOWLEDGE_BASE.get("hostel_types", {})}
    if any(k in s for k in _FEE_KWS):
        return {"kb_key": "fees", "content": KNOWLEDGE_BASE.get("fees", {})}
    if any(k in s for k in _MESS_KWS):
        return {"kb_key": "mess_info", "content": KNOWLEDGE_BASE.get("mess_info", {})}
    if any(k in s for k in _RULE_KWS):
        return {"kb_key": "faq", "content": KNOWLEDGE_BASE.get("faq", {})}
    return None


# --- SECTION 4: LLM Helpers ---

def call_llm(prompt_text: str) -> str:
    try:
        return ollama_client.invoke(prompt_text)
    except Exception as e:
        return f"LLM error: {e}"


def ask_informational_llm(question: str, context: Optional[str] = None, memory_context: Optional[str] = None) -> Dict[str, Any]:
    system_prefix = (
        "You are a helpful assistant for Hostel Management. "
        "Provide clear, concise answers using any provided context."
    )
    mc = memory_context or ""
    ctx = context or ""
    prompt = f"{system_prefix}\n\nMemory Context:\n{mc}\n\nContext:\n{ctx}\n\nQuestion:\n{question}\n"
    ans = call_llm(prompt)
    return {"answer": ans, "llm_raw": ans}


# --- SECTION 5: Utility Functions ---

def tabular_preview(rows: List[Dict[str, Any]], max_rows: int = 8) -> str:
    if not rows:
        return "(no rows)"
    headers = list(rows[0].keys())
    def trunc(v: Any) -> str:
        s = str(v)
        return (s[:57] + "...") if len(s) > 60 else s
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for i, r in enumerate(rows[:max_rows]):
        vals = [trunc(r.get(h, "")) for h in headers]
        lines.append("| " + " | ".join(vals) + " |")
    remaining = len(rows) - min(len(rows), max_rows)
    if remaining > 0:
        lines.append(f"...and {remaining} more rows")
    return "\n".join(lines)


# --- SECTION 6: RAG Helpers ---

def build_context_from_hits(hits: List[Dict[str, Any]]) -> str:
    out: List[str] = []
    for idx, h in enumerate(hits, start=1):
        src = h.get("source")
        txt = h.get("text")
        out.append(f"[{idx}] Source: {src}\n{txt}")
    return "\n\n".join(out)


def answer_with_rag(question: str, hits: List[Dict[str, Any]], memory_context: Optional[str] = None, debug: bool = False) -> Dict[str, Any]:
    ctx = build_context_from_hits(hits)
    mc = memory_context or ""
    prompt = (
        "You are a helpful assistant. Use the provided context passages to answer.\n\n"
        f"Memory Context:\n{mc}\n\nContext Passages:\n{ctx}\n\nQuestion:\n{question}\n"
    )
    ans = call_llm(prompt)
    return {
        "type": "rag",
        "answer": ans,
        "llm_raw": ans,
        "sources": [h.get("source") for h in hits],
        "kb_hits": hits if debug else None,
    }


# --- SECTION 7: Memory Fact Resolution ---
_BLOCK_Q = re.compile(r"\bblock\b", re.IGNORECASE)
_ROLL_Q = re.compile(r"\broll(?:\s*no|no)?\b", re.IGNORECASE)
_ALLERGY_Q = re.compile(r"\ballerg(?:y|ic)\b", re.IGNORECASE)
_BLOCK_NUM = re.compile(r"\bblock[s]?\s*(?:no|id|number|#|is|:)?\s*([0-9]{1,4})\b", re.IGNORECASE)


def _extract_question_fact(question: str) -> Dict[str, Any]:
    s = (question or "")
    if _BLOCK_Q.search(s):
        return {"type": "block"}
    if _ROLL_Q.search(s):
        return {"type": "rollno"}
    if _ALLERGY_Q.search(s):
        return {"type": "allergy"}
    return {}


def _answer_from_memory_fact(session_id: Optional[str], question: str, memory_hits: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    fact_q = _extract_question_fact(question)
    ftype = fact_q.get("type")
    if not ftype:
        return None
    # Search explicit facts in memory payloads
    for h in memory_hits:
        facts = h.get("facts") or {}
        if ftype in facts and facts[ftype]:
            val = facts[ftype]
            answer = f"Your {ftype} is {val}."
            return {"type": "memory_fact", "answer": answer}
    # Fallback: regex scan for block number in memory text
    if ftype == "block":
        for h in memory_hits:
            txt = str(h.get("text", ""))
            m = _BLOCK_NUM.search(txt)
            if m:
                val = m.group(1)
                answer = f"Your block appears to be {val}."
                return {"type": "memory_fact", "answer": answer}
    return None


# --- SECTION 8: Main Orchestrator ---

def orchestrate_message(question: str, session_id: Optional[str] = None, debug: bool = False) -> Dict[str, Any]:
    result: Dict[str, Any] = {"question": question}
    if session_id:
        result["session_id"] = session_id

    # 1. Retrieve semantic memory hits
    memory_hits = retrieve_semantic_memory(session_id=session_id or "", query=question, k=6) if session_id else []

    # 2. Build memory_context string
    memory_context = build_memory_context_string(session_id=session_id or "", query=question) if session_id else ""

    # Ensure conversation logs include user's question
    if session_id:
        add_to_conversation(session_id, "user", question)

    # 3. Quick memory-fact resolution
    mf = _answer_from_memory_fact(session_id, question, memory_hits)
    if mf:
        ans = mf["answer"]
        result.update({"type": mf.get("type"), "answer": ans})
        if debug:
            result["memory_used"] = True
            result["memory_context"] = memory_context
        if session_id:
            add_to_conversation(session_id, "assistant", ans)
            add_memory(session_id, ans, {"source": "memory_fact"})
        return result

    # 4. KB lookup
    kb = kb_lookup_struct(question)
    if kb and kb.get("content"):
        kb_key = kb["kb_key"]
        ctx = json.dumps(kb["content"], ensure_ascii=False)
        info = ask_informational_llm(question, context=ctx, memory_context=memory_context)
        ans = info.get("answer", "")
        result.update({"type": "kb", "kb_key": kb_key, "answer": ans, "llm_raw": info.get("llm_raw")})
        if debug:
            result["memory_used"] = True
            result["memory_context"] = memory_context
        if session_id:
            add_to_conversation(session_id, "assistant", ans)
            add_memory(session_id, ans, {"source": "kb", "kb_key": kb_key})
        return result

    # 5. Data question (BI/SQL)
    if looks_like_data_question(question):
        # Build memory context JSON from hits (facts aggregation)
        facts_acc: Dict[str, Any] = {}
        for h in memory_hits:
            facts = h.get("facts") or {}
            for k, v in facts.items():
                if k not in facts_acc and v:
                    facts_acc[k] = v
        sql_res = generate_sql_and_run(question, memory_context=facts_acc)
        preview = tabular_preview(sql_res.get("data") or [], max_rows=8) if sql_res.get("data") else "(no rows)"
        sql_txt = sql_res.get("sql") or ""
        answer = f"SQL:\n```sql\n{sql_txt}\n```\n\nPreview:\n{preview}"
        result.update({
            "type": "sql",
            "answer": answer,
            "sql": sql_txt,
            "safety_ok": sql_res.get("safety_ok"),
            "error": sql_res.get("error"),
            "llm_raw": sql_res.get("llm_raw"),
        })
        if debug:
            result["memory_used"] = True
            result["memory_context"] = memory_context
        if session_id:
            add_to_conversation(session_id, "assistant", answer)
            add_memory(session_id, answer, {"source": "sql", "sql": sql_txt})
        return result

    # 6. RAG retrieval
    rag_hits = retrieve_top_k(question, k=6, collection_name=None)
    if rag_hits:
        rag_res = answer_with_rag(question, rag_hits, memory_context=memory_context, debug=debug)
        ans = rag_res.get("answer", "")
        result.update(rag_res)
        if session_id:
            add_to_conversation(session_id, "assistant", ans)
            add_memory(session_id, ans, {"source": "rag", "hits": rag_hits})
        return result

    # 7. Fallback: informational LLM with schema + memory
    fallback_ctx = f"Schema:\n{SCHEMA_TEXT}"
    info = ask_informational_llm(question, context=fallback_ctx, memory_context=memory_context)
    ans = info.get("answer", "")
    result.update({"type": "informational", "answer": ans, "llm_raw": info.get("llm_raw")})
    if debug:
        result["memory_used"] = True
        result["memory_context"] = memory_context
    if session_id:
        add_to_conversation(session_id, "assistant", ans)
        add_memory(session_id, ans, {"source": "fallback"})
    return result
