"""向量化与入库服务（B-F03）：chunks 表 → 批量 Embedding → Qdrant upsert。"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from qdrant_client.models import PointStruct
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.repositories.chunk_repository import ChunkRepository
from app.repositories.vector_repository import VectorRepository, get_vector_repository
from app.services.embedding import EmbeddingError, embed_texts

EmbedFn = Callable[[list[str]], Awaitable[list[list[float]]]]


@dataclass
class IngestionStats:
    """一次入库的统计结果。"""

    document_count: int
    chunk_count: int
    indexed_count: int
    collection: str
    dim: int
    recreated: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "document_count": self.document_count,
            "chunk_count": self.chunk_count,
            "indexed_count": self.indexed_count,
            "collection": self.collection,
            "dim": self.dim,
            "recreated": self.recreated,
        }


def build_point(chunk: Any, vector: list[float]) -> PointStruct:
    """把 chunk 行 + 向量组装成 Qdrant point（payload 带溯源元数据）。"""
    payload = {
        "chunk_id": chunk.id,
        "doc_id": chunk.doc_id,
        "kb_id": chunk.kb_id,
        "chunk_index": chunk.chunk_index,
        "content": chunk.content,
        "filename": chunk.filename,
        "file_type": chunk.file_type,
        "token_count": chunk.token_count,
        # W9 chunk 表暂无逐片页码，预留字段供后续 B-F03 元数据增强
        "page": None,
    }
    return PointStruct(id=int(chunk.id), vector=vector, payload=payload)


async def index_chunks(
    db: AsyncSession,
    *,
    doc_id: str | None = None,
    kb_id: str | None = None,
    recreate: bool = False,
    vector_repo: VectorRepository | None = None,
    embed_fn: EmbedFn | None = None,
) -> IngestionStats:
    """读取 chunks 表 → 批量 Embedding → 写入 Qdrant。

    - doc_id：只处理该文档（并先删该文档旧点，保证切片变更后无残留）
    - kb_id：只处理该知识库的切片
    - recreate=True：先删集合重建（全量重建索引）
    - point id = chunks.id：重复执行幂等
    """
    repo = vector_repo or get_vector_repository()
    embed = embed_fn or embed_texts

    chunks = await ChunkRepository.list_for_index(db, doc_id=doc_id, kb_id=kb_id)
    await repo.ensure_collection(recreate=recreate)
    if not chunks:
        return IngestionStats(
            document_count=0,
            chunk_count=0,
            indexed_count=0,
            collection=repo.collection,
            dim=repo.dim,
            recreated=recreate,
        )

    vectors: list[list[float]] = []
    for start in range(0, len(chunks), settings.EMBEDDING_BATCH_SIZE):
        batch = chunks[start : start + settings.EMBEDDING_BATCH_SIZE]
        vectors.extend(await embed([chunk.content for chunk in batch]))
    if len(vectors) != len(chunks):
        raise EmbeddingError(
            f"向量数量与切片数量不一致：{len(vectors)} != {len(chunks)}"
        )

    points = [
        build_point(chunk, vector)
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]
    if doc_id and not recreate:
        await repo.delete_by_doc(doc_id)
    indexed = await repo.upsert(points)
    return IngestionStats(
        document_count=len({chunk.doc_id for chunk in chunks}),
        chunk_count=len(chunks),
        indexed_count=indexed,
        collection=repo.collection,
        dim=repo.dim,
        recreated=recreate,
    )
