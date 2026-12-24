"""文档汇总数据访问（B-F07）：按 doc_id 聚合 chunks 表，不建冗余文档表。"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chunk import Chunk


class DocumentRepository:
    """基于 chunks 表聚合出文档维度的列表与统计。"""

    @staticmethod
    async def list_documents(
        db: AsyncSession, *, kb_id: str | None = None
    ) -> list[dict]:
        stmt = (
            select(
                Chunk.doc_id,
                func.min(Chunk.kb_id).label("kb_id"),
                func.min(Chunk.filename).label("filename"),
                func.min(Chunk.file_type).label("file_type"),
                func.count(Chunk.id).label("chunk_count"),
                func.coalesce(func.sum(Chunk.token_count), 0).label("total_tokens"),
                func.max(Chunk.created_at).label("created_at"),
            )
            .group_by(Chunk.doc_id)
            .order_by(func.max(Chunk.created_at).desc())
        )
        if kb_id:
            stmt = stmt.where(Chunk.kb_id == kb_id)
        rows = (await db.execute(stmt)).mappings().all()
        return [dict(row) for row in rows]

    @staticmethod
    async def get_document(db: AsyncSession, doc_id: str) -> dict | None:
        stmt = (
            select(
                Chunk.doc_id,
                func.min(Chunk.kb_id).label("kb_id"),
                func.min(Chunk.filename).label("filename"),
                func.min(Chunk.file_type).label("file_type"),
                func.count(Chunk.id).label("chunk_count"),
                func.coalesce(func.sum(Chunk.token_count), 0).label("total_tokens"),
                func.max(Chunk.created_at).label("created_at"),
            )
            .where(Chunk.doc_id == doc_id)
            .group_by(Chunk.doc_id)
        )
        row = (await db.execute(stmt)).mappings().first()
        return dict(row) if row else None
