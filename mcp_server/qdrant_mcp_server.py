"""
MCP Server — Semantic Search with Qdrant Vector Database
=========================================================
Exposes semantic search capabilities as MCP tools so that
Claude / any MCP-compatible agent can:
  • Create and manage Qdrant collections
  • Add text documents (auto-embedded locally via FastEmbed)
  • Search by natural-language query (semantic similarity)
  • Delete documents or entire collections

Embedding model : BAAI/bge-small-en-v1.5 (FastEmbed, runs 100% locally)
Vector size     : 384 dimensions, cosine distance
Transport       : stdio (default) — works with Claude Desktop & MCP CLI

Dependencies (add to requirements.txt):
    qdrant-client[fastembed]
    mcp[cli]
    python-dotenv

Run:
    python qdrant_mcp_server.py
    # or
    mcp run qdrant_mcp_server.py
"""

import os
import uuid
from typing import Optional

import httpx
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    PointStruct,
    VectorParams,
    Filter,
    FieldCondition,
    MatchValue,
    PointIdsList,
)

# ---------------------------------------------------------------------------
# Config — loaded from .env
# ---------------------------------------------------------------------------
load_dotenv()

QDRANT_URL     = os.getenv("QDRANT_URL",     "http://localhost:6333")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY", None)
OLLAMA_URL     = os.getenv("OLLAMA_URL",     "http://localhost:11434")
EMBED_MODEL    = os.getenv("EMBED_MODEL",    "nomic-embed-text")
VECTOR_SIZE    = int(os.getenv("VECTOR_SIZE", "768"))

# ---------------------------------------------------------------------------
# Qdrant client (singleton)
# ---------------------------------------------------------------------------
client = QdrantClient(
    url=QDRANT_URL,
    api_key=QDRANT_API_KEY,
    prefer_grpc=False,
)

# ---------------------------------------------------------------------------
# Embedding — via Ollama HTTP API (nomic-embed-text, 768 dims)
# ---------------------------------------------------------------------------
def _embed_texts(texts: list[str]) -> list[list[float]]:
    """
    Call the Ollama /api/embed endpoint and return a list of float vectors.
    Requires Ollama running with: ollama pull nomic-embed-text
    """
    resp = httpx.post(
        f"{OLLAMA_URL}/api/embed",
        json={"model": EMBED_MODEL, "input": texts},
        timeout=120.0,
    )
    resp.raise_for_status()
    return resp.json()["embeddings"]


# ---------------------------------------------------------------------------
# Recursive Character Text Splitter
# ---------------------------------------------------------------------------
def _merge_splits(
    splits: list[str],
    separator: str,
    chunk_size: int,
    chunk_overlap: int,
) -> list[str]:
    """Merge small splits into chunks up to chunk_size with overlap."""
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    for split in splits:
        split_len = len(split)
        sep_len = len(separator) if current else 0
        if current_len + sep_len + split_len > chunk_size and current:
            chunks.append(separator.join(current).strip())
            # Retain overlap: keep last tokens whose total length <= chunk_overlap
            overlap: list[str] = []
            overlap_len = 0
            for part in reversed(current):
                if overlap_len + len(part) + len(separator) <= chunk_overlap:
                    overlap.insert(0, part)
                    overlap_len += len(part) + len(separator)
                else:
                    break
            current = overlap
            current_len = overlap_len
        current.append(split)
        current_len += split_len + (len(separator) if len(current) > 1 else 0)

    if current:
        chunks.append(separator.join(current).strip())
    return [c for c in chunks if c.strip()]


def recursive_text_splitter(
    text: str,
    chunk_size: int = 512,
    chunk_overlap: int = 64,
    separators: Optional[list[str]] = None,
) -> list[str]:
    """
    Split text recursively by a hierarchy of separators (coarser → finer).
    Mirrors LangChain's RecursiveCharacterTextSplitter logic without the dependency.

    Args:
        text:          Input text to split.
        chunk_size:    Maximum characters per chunk (default 512).
        chunk_overlap: Characters of overlap between consecutive chunks (default 64).
        separators:    Ordered list of separators to try. Defaults to
                       ["\n\n", "\n", ". ", "! ", "? ", ", ", " ", ""].

    Returns:
        List of text chunks.
    """
    if separators is None:
        separators = ["\n\n", "\n", ". ", "! ", "? ", ", ", " ", ""]

    # Pick the first separator that actually appears in the text
    separator = separators[-1]  # fallback: char-by-char
    remaining_seps: list[str] = []
    for sep in separators:
        if sep == "" or sep in text:
            separator = sep
            idx = separators.index(sep)
            remaining_seps = separators[idx + 1:]
            break

    # Split and categorise each piece
    raw_splits = text.split(separator) if separator else list(text)
    good_splits: list[str] = []
    final_chunks: list[str] = []

    for split in raw_splits:
        if not split.strip():
            continue
        if len(split) <= chunk_size:
            good_splits.append(split)
        else:
            # Flush accumulated good splits first
            if good_splits:
                final_chunks.extend(_merge_splits(good_splits, separator, chunk_size, chunk_overlap))
                good_splits = []
            # Recurse into oversized piece with finer separators
            if remaining_seps:
                final_chunks.extend(recursive_text_splitter(split, chunk_size, chunk_overlap, remaining_seps))
            else:
                # Hard split as last resort
                step = max(1, chunk_size - chunk_overlap)
                final_chunks.extend(split[i:i + chunk_size] for i in range(0, len(split), step))

    if good_splits:
        final_chunks.extend(_merge_splits(good_splits, separator, chunk_size, chunk_overlap))

    return [c for c in final_chunks if c.strip()]

# ---------------------------------------------------------------------------
# MCP Server
# ---------------------------------------------------------------------------
mcp = FastMCP(
    name="Qdrant Semantic Search",
    instructions=(
        "You have access to a Qdrant vector database for semantic search. "
        "Use these tools to create collections, add documents (with automatic "
        "recursive text splitting), perform semantic similarity searches, and "
        "manage the vector store. "
        "Embeddings are generated by nomic-embed-text via Ollama (768 dimensions, "
        "cosine similarity) — no external API key required."
    ),
)


# ── CREATE COLLECTION ────────────────────────────────────────────────────────
@mcp.tool(
    name="create_collection",
    description=(
        "Create a new Qdrant collection to store embedded documents. "
        "Each collection is an independent vector namespace."
    ),
)
def create_collection(
    collection_name: str,
    vector_size: int = VECTOR_SIZE,
    distance: str = "Cosine",
) -> dict:
    """
    Create a new collection in the Qdrant vector store.

    Args:
        collection_name: Unique name for the collection (e.g. 'documents', 'faqs').
        vector_size:     Dimension of the embedding vectors (default 384 for bge-small).
        distance:        Similarity metric — 'Cosine', 'Dot', or 'Euclid' (default 'Cosine').

    Returns:
        Success or error message.
    """
    distance_map = {
        "Cosine": Distance.COSINE,
        "Dot":    Distance.DOT,
        "Euclid": Distance.EUCLID,
    }
    dist = distance_map.get(distance, Distance.COSINE)

    try:
        client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=vector_size, distance=dist),
        )
        return {
            "status":  "created",
            "collection": collection_name,
            "vector_size": vector_size,
            "distance": distance,
        }
    except Exception as e:
        return {"error": str(e)}


# ── LIST COLLECTIONS ─────────────────────────────────────────────────────────
@mcp.tool(
    name="list_collections",
    description="List all existing collections in the Qdrant vector database.",
)
def list_collections() -> list[dict]:
    """
    Retrieve all collections currently stored in Qdrant.

    Returns:
        List of dicts with collection names and their point counts.
    """
    try:
        cols = client.get_collections().collections
        result = []
        for col in cols:
            info = client.get_collection(col.name)
            result.append({
                "name":         col.name,
                "points_count": info.points_count,
                "vector_size":  info.config.params.vectors.size,
                "distance":     str(info.config.params.vectors.distance),
            })
        return result
    except Exception as e:
        return [{"error": str(e)}]


# ── GET COLLECTION INFO ───────────────────────────────────────────────────────
@mcp.tool(
    name="get_collection_info",
    description="Get detailed information about a specific Qdrant collection.",
)
def get_collection_info(collection_name: str) -> dict:
    """
    Retrieve metadata and statistics for a single collection.

    Args:
        collection_name: Name of the collection to inspect.

    Returns:
        Dict with points count, vector config, and status.
    """
    try:
        info = client.get_collection(collection_name)
        return {
            "name":         collection_name,
            "status":       str(info.status),
            "points_count": info.points_count,
            "vector_size":  info.config.params.vectors.size,
            "distance":     str(info.config.params.vectors.distance),
        }
    except Exception as e:
        return {"error": str(e)}


# ── ADD DOCUMENTS ─────────────────────────────────────────────────────────────
@mcp.tool(
    name="add_documents",
    description=(
        "Embed and store one or more text documents into a Qdrant collection. "
        "Long texts are automatically split with a recursive character text splitter "
        "before embedding via nomic-embed-text (Ollama, 768 dims). "
        "Each chunk can carry arbitrary metadata as key=value pairs."
    ),
)
def add_documents(
    collection_name: str,
    texts: list[str],
    metadata: Optional[list[dict]] = None,
    ids: Optional[list[str]] = None,
    auto_split: bool = True,
    chunk_size: int = 512,
    chunk_overlap: int = 64,
) -> dict:
    """
    Split (optionally), embed, and upsert text documents into a Qdrant collection.

    Args:
        collection_name: Target collection name.
        texts:           List of text strings to embed and store.
        metadata:        Optional list of dicts (one per input text) with extra payload fields.
                         Example: [{"source": "wiki", "lang": "en"}, ...]
        ids:             Optional list of string UUIDs for input texts. Auto-generated if omitted.
        auto_split:      If True (default), split each text with recursive_text_splitter.
        chunk_size:      Max characters per chunk when auto_split=True (default 512).
        chunk_overlap:   Overlap characters between consecutive chunks (default 64).

    Returns:
        Dict with the total number of chunks inserted and their IDs.
    """
    if not texts:
        return {"error": "No texts provided."}

    base_meta = metadata if metadata else [{} for _ in texts]
    if len(base_meta) != len(texts):
        return {"error": "metadata list length must match texts list length."}

    # ── Split texts into chunks ────────────────────────────────────────────
    all_chunks: list[str] = []
    all_payloads: list[dict] = []
    all_ids: list[str] = []
    base_ids = ids if ids else [str(uuid.uuid4()) for _ in texts]

    for doc_idx, (text, meta, base_id) in enumerate(zip(texts, base_meta, base_ids)):
        if auto_split:
            chunks = recursive_text_splitter(text, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        else:
            chunks = [text]

        for chunk_idx, chunk in enumerate(chunks):
            all_chunks.append(chunk)
            # Payload: original metadata + chunk provenance
            payload = dict(meta)
            payload["text"]      = chunk
            payload["doc_id"]    = base_id
            payload["doc_index"] = doc_idx
            payload["chunk_index"] = chunk_idx
            all_payloads.append(payload)
            # Deterministic chunk ID derived from base doc ID
            all_ids.append(f"{base_id}__chunk_{chunk_idx}" if auto_split and len(chunks) > 1 else base_id)

    if not all_chunks:
        return {"error": "Text splitting produced no chunks."}

    try:
        # ── Embed via Ollama ───────────────────────────────────────────────
        embeddings = _embed_texts(all_chunks)

        points = [
            PointStruct(id=all_ids[i], vector=embeddings[i], payload=all_payloads[i])
            for i in range(len(all_chunks))
        ]

        client.upsert(collection_name=collection_name, points=points)

        return {
            "status":      "inserted",
            "docs_input":  len(texts),
            "chunks_stored": len(all_chunks),
            "ids":         all_ids,
        }
    except Exception as e:
        return {"error": str(e)}


# ── SEMANTIC SEARCH ───────────────────────────────────────────────────────────
@mcp.tool(
    name="semantic_search",
    description=(
        "Perform a semantic similarity search in a Qdrant collection using a natural-language query. "
        "Returns the most relevant documents ranked by vector similarity score."
    ),
)
def semantic_search(
    collection_name: str,
    query: str,
    top_k: int = 5,
    score_threshold: Optional[float] = None,
    filter_key: Optional[str] = None,
    filter_value: Optional[str] = None,
) -> list[dict]:
    """
    Search for documents semantically similar to the query text.

    Args:
        collection_name:  Collection to search in.
        query:            Natural-language search query.
        top_k:            Number of top results to return (default 5).
        score_threshold:  Minimum similarity score (0.0–1.0). Filters out weak matches.
        filter_key:       Optional payload field name to filter by (e.g. 'source').
        filter_value:     Value to match for filter_key (e.g. 'wiki').

    Returns:
        List of matching documents with their text, score, and metadata.
    """
    try:
        # Embed the query using the public FastEmbed API
        query_vector = _embed_texts([query])[0]

        # Optional metadata filter
        search_filter = None
        if filter_key and filter_value:
            search_filter = Filter(
                must=[FieldCondition(
                    key=filter_key,
                    match=MatchValue(value=filter_value),
                )]
            )

        results = client.search(
            collection_name=collection_name,
            query_vector=query_vector,
            limit=top_k,
            score_threshold=score_threshold,
            query_filter=search_filter,
            with_payload=True,
        )

        return [
            {
                "id":      str(hit.id),
                "score":   round(hit.score, 4),
                "text":    hit.payload.get("text", ""),
                "metadata": {k: v for k, v in hit.payload.items() if k != "text"},
            }
            for hit in results
        ]
    except Exception as e:
        return [{"error": str(e)}]


# ── DELETE DOCUMENT ───────────────────────────────────────────────────────────
@mcp.tool(
    name="delete_document",
    description="Delete a single document from a Qdrant collection by its ID.",
)
def delete_document(collection_name: str, document_id: str) -> dict:
    """
    Remove a specific point (document) from the collection.

    Args:
        collection_name: Name of the target collection.
        document_id:     The UUID string of the document to delete.

    Returns:
        Success or error message.
    """
    try:
        client.delete(
            collection_name=collection_name,
            points_selector=PointIdsList(points=[document_id]),
        )
        return {"status": "deleted", "id": document_id}
    except Exception as e:
        return {"error": str(e)}


# ── DELETE COLLECTION ─────────────────────────────────────────────────────────
@mcp.tool(
    name="delete_collection",
    description="Permanently delete an entire Qdrant collection and all its documents.",
)
def delete_collection(collection_name: str) -> dict:
    """
    Drop a collection entirely from Qdrant (irreversible).

    Args:
        collection_name: Name of the collection to delete.

    Returns:
        Success or error message.
    """
    try:
        client.delete_collection(collection_name=collection_name)
        return {"status": "deleted", "collection": collection_name}
    except Exception as e:
        return {"error": str(e)}


# ── SCROLL / LIST DOCUMENTS ───────────────────────────────────────────────────
@mcp.tool(
    name="list_documents",
    description=(
        "Retrieve stored documents from a Qdrant collection without a search query. "
        "Useful for browsing or auditing stored content."
    ),
)
def list_documents(
    collection_name: str,
    limit: int = 10,
    offset: Optional[str] = None,
) -> dict:
    """
    Scroll through documents in a collection (no embedding needed).

    Args:
        collection_name: Name of the collection.
        limit:           Number of documents to return (default 10).
        offset:          Point ID to start scrolling from (for pagination).

    Returns:
        Dict with list of documents and a next_offset for pagination.
    """
    try:
        results, next_offset = client.scroll(
            collection_name=collection_name,
            limit=limit,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        return {
            "documents": [
                {
                    "id":       str(p.id),
                    "text":     p.payload.get("text", ""),
                    "metadata": {k: v for k, v in p.payload.items() if k != "text"},
                }
                for p in results
            ],
            "next_offset": str(next_offset) if next_offset else None,
        }
    except Exception as e:
        return {"error": str(e)}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    transport = os.getenv("MCP_TRANSPORT", "stdio")

    if transport == "sse":
        # Docker / remote agent mode — exposes HTTP SSE endpoint
        host = os.getenv("MCP_HOST", "0.0.0.0")
        port = int(os.getenv("MCP_PORT", "8002"))
        mcp.settings.host = host
        mcp.settings.port = port
        print(f"[mcp-qdrant-search] Starting SSE server on http://{host}:{port}/sse")
        mcp.run(transport="sse")
    else:
        # Local mode — stdio for Claude Desktop / MCP CLI
        mcp.run(transport="stdio")
