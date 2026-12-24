"""知识库管理服务（B-F07）：文档增删改查、重建索引与状态统计。"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.repositories.chunk_repository import ChunkRepository
from app.repositories.document_repository import DocumentRepository
from app.repositories.vector_repository import VectorRepository, get_vector_repository
from app.services.ingestion_service import EmbedFn, IngestionStats, index_chunks

RebuildFn = Callable[..., Awaitable[IngestionStats]]


@dataclass
class KBStatus:
    """知识库后台状态总览。"""

    kb_id: str | None
    document_count: int
    chunk_count: int
    vector_count: int
    collection: str
    dim: int
    index_ready: bool
    min_score: float
    embedding_model: str
    llm_model: str


async def list_documents(
    db: AsyncSession, *, kb_id: str | None = None
) -> list[dict[str, Any]]:
    return await DocumentRepository.list_documents(db, kb_id=kb_id)


async def get_document(db: AsyncSession, doc_id: str) -> dict[str, Any] | None:
    return await DocumentRepository.get_document(db, doc_id)


async def delete_document(
    db: AsyncSession,
    doc_id: str,
    *,
    vector_repo: VectorRepository | None = None,
) -> int:
    """删除文档：先删向量点再删 chunks，避免索引残留；返回删除切片数。"""
    doc = await get_document(db, doc_id)
    if doc is None:
        return 0
    repo = vector_repo or get_vector_repository()
    await repo.delete_by_doc(doc_id)
    return await ChunkRepository.delete_by_doc(db, doc_id)


async def rebuild_index(
    db: AsyncSession,
    *,
    kb_id: str | None = None,
    doc_id: str | None = None,
    recreate: bool = False,
    vector_repo: VectorRepository | None = None,
    embed_fn: EmbedFn | None = None,
    index_fn: RebuildFn | None = None,
) -> IngestionStats:
    """重建索引：全量可 recreate；指定 kb_id/doc_id 时仅清对应范围向量，不误删其他库。"""
    repo = vector_repo or get_vector_repository()
    scoped = bool(kb_id or doc_id)
    if scoped and recreate:
        if doc_id:
            await repo.delete_by_doc(doc_id)
        else:
            await repo.delete_by_kb(kb_id)  # type: ignore[arg-type]
        recreate = False
    return await (index_fn or index_chunks)(
        db,
        doc_id=doc_id,
        kb_id=kb_id,
        recreate=recreate,
        vector_repo=repo,
        embed_fn=embed_fn,
    )


async def get_status(
    db: AsyncSession,
    *,
    kb_id: str | None = None,
    vector_repo: VectorRepository | None = None,
) -> KBStatus:
    """汇总文档数、切片数、向量数与索引就绪状态。"""
    docs = await list_documents(db, kb_id=kb_id)
    chunk_count = sum(int(doc["chunk_count"]) for doc in docs)
    repo = vector_repo or get_vector_repository()
    vector_count = await repo.count()
    return KBStatus(
        kb_id=kb_id,
        document_count=len(docs),
        chunk_count=chunk_count,
        vector_count=vector_count,
        collection=repo.collection,
        dim=repo.dim,
        index_ready=vector_count > 0,
        min_score=settings.RAG_MIN_SCORE,
        embedding_model=settings.EMBEDDING_MODEL,
        llm_model=settings.LLM_MODEL,
    )
