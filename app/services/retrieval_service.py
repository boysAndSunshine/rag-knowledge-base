"""语义检索服务（B-F04）：问题向量化 → Qdrant Top-K → 带分数的切片结果。"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.core.config import settings
from app.repositories.vector_repository import VectorRepository, get_vector_repository
from app.services.embedding import embed_query

EmbedQueryFn = Callable[[str], Awaitable[list[float]]]


@dataclass
class RetrievedChunk:
    """一条检索命中：切片内容 + 相似度分数 + 溯源元数据。"""

    chunk_id: int | None
    doc_id: str | None
    kb_id: str | None
    chunk_index: int | None
    filename: str | None
    content: str
    score: float


async def semantic_search(
    query: str,
    *,
    top_k: int | None = None,
    kb_id: str | None = None,
    vector_repo: VectorRepository | None = None,
    embed_fn: EmbedQueryFn | None = None,
) -> list[RetrievedChunk]:
    """问题向量化后在 Qdrant 中做 Top-K 余弦相似度检索。"""
    query = query.strip()
    if not query:
        raise ValueError("query 不能为空")

    top_k = top_k or settings.RETRIEVAL_TOP_K
    embed = embed_fn or embed_query
    vector = await embed(query)

    repo = vector_repo or get_vector_repository()
    hits = await repo.search(vector, top_k=top_k, kb_id=kb_id)

    results: list[RetrievedChunk] = []
    for hit in hits:
        payload = hit.payload or {}
        results.append(
            RetrievedChunk(
                chunk_id=payload.get("chunk_id", hit.id),
                doc_id=payload.get("doc_id"),
                kb_id=payload.get("kb_id"),
                chunk_index=payload.get("chunk_index"),
                filename=payload.get("filename"),
                content=payload.get("content", ""),
                score=float(hit.score),
            )
        )
    return results
