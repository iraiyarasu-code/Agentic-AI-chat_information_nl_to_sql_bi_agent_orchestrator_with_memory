import os
import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct

# Embedding providers
_PROVIDER = os.getenv("EMBED_PROVIDER", "local").strip().lower()
_LOCAL_MODEL_NAME = os.getenv("LOCAL_EMBED_MODEL", "all-MiniLM-L6-v2")
_QDRANT_HOST = os.getenv("QDRANT_HOST", "localhost")
_QDRANT_PORT = int(os.getenv("QDRANT_PORT", "6333"))
_DEFAULT_COLLECTION = os.getenv("QDRANT_COLLECTION", "hostel_kb")

_client: Optional[QdrantClient] = None
_local_model = None  # Lazy-loaded SentenceTransformer


def _get_qdrant_client() -> QdrantClient:
    global _client
    if _client is None:
        _client = QdrantClient(host=_QDRANT_HOST, port=_QDRANT_PORT)
    return _client


# --- Embeddings ---

def _ensure_local_model():
    global _local_model
    if _local_model is None:
        from sentence_transformers import SentenceTransformer
        _local_model = SentenceTransformer(_LOCAL_MODEL_NAME)
    return _local_model


def _embed_local(texts: List[str]) -> List[List[float]]:
    model = _ensure_local_model()
    vectors = model.encode(texts, normalize_embeddings=False)
    return [[float(x) for x in vec] for vec in vectors]


def _get_local_vector_size() -> int:
    model = _ensure_local_model()
    try:
        return int(model.get_sentence_embedding_dimension())
    except Exception:
        # Fallback to env or typical MiniLM dim
        return int(os.getenv("EMBED_DIM", "384"))


def _embed_openai(texts: List[str]) -> List[List[float]]:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY not set for OpenAI embeddings")
    embed_model = os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small")
    try:
        from openai import OpenAI
    except Exception as e:
        raise RuntimeError("OpenAI package not available. Install 'openai' to use OpenAI embeddings.") from e

    client = OpenAI(api_key=api_key)
    resp = client.embeddings.create(model=embed_model, input=texts)
    return [list(d.embedding) for d in resp.data]


def _get_openai_vector_size() -> int:
    # Default to common dims; allow override via env
    return int(os.getenv("EMBED_DIM", "1536"))


def embed_texts(texts: List[str]) -> List[List[float]]:
    provider = _PROVIDER
    if provider == "local":
        return _embed_local(texts)
    elif provider == "openai":
        return _embed_openai(texts)
    else:
        raise ValueError(f"Unsupported EMBED_PROVIDER: {provider}")


def _get_vector_size() -> int:
    provider = _PROVIDER
    if provider == "local":
        return _get_local_vector_size()
    elif provider == "openai":
        return _get_openai_vector_size()
    else:
        raise ValueError(f"Unsupported EMBED_PROVIDER: {provider}")


# --- Qdrant Collection Management ---

def create_collection_if_not_exists(collection_name: str, vector_size: int) -> None:
    client = _get_qdrant_client()
    try:
        client.get_collection(collection_name)
        return
    except Exception:
        pass
    client.create_collection(
        collection_name=collection_name,
        vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
    )


# --- Text Chunking ---

def chunk_text(text: str, max_chars: int = 1200) -> List[str]:
    if text is None:
        return []
    lines = str(text).splitlines()
    chunks: List[str] = []
    current: List[str] = []
    current_len = 0

    def flush():
        nonlocal current, current_len
        if current:
            chunks.append("\n".join(current).strip())
            current = []
            current_len = 0

    for line in lines:
        if len(line) > max_chars:
            flush()
            for i in range(0, len(line), max_chars):
                chunks.append(line[i : i + max_chars])
            continue
        if current_len + len(line) + (1 if current else 0) > max_chars:
            flush()
        current.append(line)
        current_len += len(line) + (1 if current_len > 0 else 0)
    flush()
    return [c for c in chunks if c]


# --- JSON to Passages ---

def json_to_passages(obj: Any, prefix: str = "") -> List[str]:
    results: List[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{prefix}.{k}" if prefix else str(k)
            results.extend(json_to_passages(v, p))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            p = f"{prefix}[{i}]" if prefix else f"[{i}]"
            results.extend(json_to_passages(v, p))
    else:
        val = str(obj)
        pfx = prefix if prefix else "value"
        results.append(f"{pfx}: {val}")
    return results


# --- Ingest KB Folder ---

def ingest_kb_folder(kb_folder: str, collection_name: Optional[str] = None) -> None:
    collection = collection_name or _DEFAULT_COLLECTION
    vector_size = _get_vector_size()
    create_collection_if_not_exists(collection, vector_size)

    kb_path = Path(kb_folder)
    if not kb_path.exists() or not kb_path.is_dir():
        raise FileNotFoundError(f"KB folder not found: {kb_folder}")

    texts: List[str] = []
    payloads: List[Dict[str, Any]] = []

    for jf in kb_path.glob("*.json"):
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
        except Exception:
            continue
        passages = json_to_passages(data)
        for p in passages:
            for ch in chunk_text(p):
                texts.append(ch)
                payloads.append({"source": jf.name, "text": ch})

    if not texts:
        return

    # Embed all chunks and upsert in batches
    client = _get_qdrant_client()
    batch_size = 128
    for i in range(0, len(texts), batch_size):
        batch_texts = texts[i : i + batch_size]
        batch_payloads = payloads[i : i + batch_size]
        try:
            vectors = embed_texts(batch_texts)
        except Exception as e:
            # Skip this batch on embedding failure
            continue
        points = [
            PointStruct(id=str(uuid.uuid4()), vector=vectors[j], payload=batch_payloads[j])
            for j in range(len(vectors))
        ]
        try:
            client.upsert(collection_name=collection, points=points)
        except Exception:
            # Best-effort; continue
            pass


# --- Retrieval ---

def retrieve_top_k(query: str, k: int = 5, collection_name: Optional[str] = None) -> List[Dict[str, Any]]:
    collection = collection_name or _DEFAULT_COLLECTION
    try:
        vectors = embed_texts([query])
        qvec = vectors[0]
    except Exception as e:
        return []

    client = _get_qdrant_client()
    try:
        res = client.search(
            collection_name=collection,
            query_vector=qvec,
            limit=k,
            with_payload=True,
        )
        out: List[Dict[str, Any]] = []
        for sp in res:
            payload = getattr(sp, "payload", {}) or {}
            out.append({
                "id": getattr(sp, "id", None),
                "score": getattr(sp, "score", None),
                "source": payload.get("source"),
                "text": payload.get("text"),
            })
        return out
    except Exception:
        # Fallback to HTTP API
        try:
            url = f"http://{_QDRANT_HOST}:{_QDRANT_PORT}/collections/{collection}/points/search"
            r = requests.post(url, json={"vector": qvec, "limit": k, "with_payload": True}, timeout=30)
            r.raise_for_status()
            data = r.json()
            results = data.get("result", [])
            out: List[Dict[str, Any]] = []
            for sp in results:
                payload = sp.get("payload", {}) or {}
                out.append({
                    "id": sp.get("id"),
                    "score": sp.get("score"),
                    "source": payload.get("source"),
                    "text": payload.get("text"),
                })
            return out
        except Exception:
            return []
