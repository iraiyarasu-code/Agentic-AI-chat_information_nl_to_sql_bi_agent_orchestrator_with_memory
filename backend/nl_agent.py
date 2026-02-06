import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
from urllib.parse import quote_plus

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from langchain_core.prompts import PromptTemplate

from ollama_client import get_ollama_client

# --- Schema pretext loading ---
SCHEMA_TEXT: str = ""


def _resolve_schema_path() -> Optional[Path]:
    """Resolve the schema pretext path using env var and relative locations.
    Order:
      1. Env var SCHEMA_PRETEXT (if absolute, use directly; if relative, resolve against script dir)
      2. ./schema_pretext.txt next to script
      3. ../schema_pretext.txt (parent dir)
    """
    env_path = os.getenv("SCHEMA_PRETEXT", "schema_pretext.txt")
    script_dir = Path(__file__).resolve().parent

    candidate_paths: List[Path] = []
    p = Path(env_path)
    if p.is_absolute():
        candidate_paths.append(p)
    else:
        candidate_paths.append(script_dir / p)
    candidate_paths.append(script_dir / "schema_pretext.txt")
    candidate_paths.append(script_dir.parent / "schema_pretext.txt")

    for cp in candidate_paths:
        if cp.exists() and cp.is_file():
            return cp
    return None


try:
    sp = _resolve_schema_path()
    if sp is not None:
        SCHEMA_TEXT = sp.read_text(encoding="utf-8")
    else:
        SCHEMA_TEXT = ""
except Exception:
    SCHEMA_TEXT = ""

# --- Database engine (MSSQL via pyodbc) ---
_engine: Optional[Engine] = None


def _build_odbc_conn_str(user: str, password: str, host: str, db: str) -> str:
    driver = "ODBC Driver 18 for SQL Server"
    odbc = (
        f"DRIVER={{{driver}}};SERVER={host};DATABASE={db};"
        f"UID={user};PWD={password};Encrypt=yes;TrustServerCertificate=yes;"
    )
    return odbc


def _get_engine() -> Engine:
    global _engine
    if _engine is not None:
        return _engine

    user = os.getenv("DB_USER", "")
    password = os.getenv("DB_PASSWORD", "")
    host = os.getenv("DB_HOST", "")
    db = os.getenv("DB_NAME", "")

    odbc_str = _build_odbc_conn_str(user, password, host, db)
    odbc_url = quote_plus(odbc_str)
    url = f"mssql+pyodbc:///?odbc_connect={odbc_url}"
    _engine = create_engine(url, pool_pre_ping=True, fast_executemany=False)
    return _engine

# --- Prompt Template ---
_template = (
    "You are a BI assistant for a Hostel Management System. "
    "Generate SELECT-only SQL for Microsoft SQL Server (MSSQL). "
    "Use the provided memory_context JSON to fill defaults (e.g., block, rollno, allergies) "
    "when the user omits details. Only output SQL inside triple backticks. "
    "If the request is ambiguous, ask ONE clarifying question instead of guessing. "
    "If the user attempts INSERT/UPDATE/DELETE, respond exactly: This requires the Management Agent.\n\n"
    "Memory Context (JSON):\n{memory_context}\n\n"
    "Schema Reference:\n{schema_text}\n\n"
    "User Question:\n{question}\n\n"
    "Rules:\n"
    "- Output ONLY SQL inside ```sql ... ``` or ``` ... ```\n"
    "- SELECT statements only\n"
    "- No explanations outside code fences\n"
)
PROMPT = PromptTemplate(
    input_variables=["memory_context", "schema_text", "question"],
    template=_template,
)

# --- SQL extraction and safety ---
_BACKTICK_SQL = re.compile(r"```\s*sql\s*(.*?)```", re.IGNORECASE | re.DOTALL)
_BACKTICK_ANY = re.compile(r"```\s*(.*?)```", re.IGNORECASE | re.DOTALL)
_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|truncate|create)\b",
    re.IGNORECASE,
)
_BLOCK_SEQ = re.compile(r";\s*--")


def _extract_sql(text: str) -> str:
    if not isinstance(text, str):
        return ""
    m = _BACKTICK_SQL.search(text)
    if m:
        return m.group(1).strip()
    m = _BACKTICK_ANY.search(text)
    if m:
        return m.group(1).strip()
    return text.strip()


def is_safe(sql: str) -> bool:
    if not sql:
        return False
    # Must contain SELECT
    if re.search(r"\bselect\b", sql, re.IGNORECASE) is None:
        return False
    # Forbid dangerous operations and patterns
    if _FORBIDDEN.search(sql):
        return False
    if _BLOCK_SEQ.search(sql):
        return False
    return True

# --- Main function ---

def _to_json_str(mc: Union[str, Dict[str, Any]]) -> str:
    if isinstance(mc, str):
        return mc
    try:
        import json
        return json.dumps(mc, ensure_ascii=False)
    except Exception:
        return str(mc)


def generate_sql_and_run(question: str, memory_context: Union[str, Dict[str, Any]] = "") -> Dict[str, Any]:
    """Generate SQL via LLM and execute if safe.
    Returns a dict with keys: prompt, llm_raw, sql, safety_ok, error, data
    """
    client = get_ollama_client()

    mc_json = _to_json_str(memory_context)
    prompt = PROMPT.format(memory_context=mc_json, schema_text=SCHEMA_TEXT, question=question)

    result: Dict[str, Any] = {
        "prompt": prompt,
        "llm_raw": "",
        "sql": "",
        "safety_ok": False,
        "error": None,
        "data": None,
    }

    try:
        llm_resp = client.invoke(prompt)
        result["llm_raw"] = llm_resp
        sql = _extract_sql(llm_resp)
        result["sql"] = sql

        if not is_safe(sql):
            result["safety_ok"] = False
            if not sql:
                result["error"] = "No SQL found in LLM response."
            else:
                result["error"] = "SQL failed safety checks."
            return result

        # Execute SQL safely (read-only expected)
        try:
            engine = _get_engine()
            df = pd.read_sql(sql, con=engine)
            result["data"] = df.to_dict(orient="records")
            result["safety_ok"] = True
            return result
        except Exception as e:
            result["error"] = f"DB execution error: {e}"
            return result

    except Exception as e:
        result["error"] = f"LLM invocation error: {e}"
        return result
