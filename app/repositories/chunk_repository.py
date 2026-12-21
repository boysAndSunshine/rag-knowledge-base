"""切片表数据访问（chunk 表）：按 doc_id 幂等替换、按序号查询。"""
from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chunk import Chunk
from app.services.chunker import TextChunk


class ChunkRepository:
    """chunks 表的读写封装，不包含业务逻辑。"""

    @staticmethod
    async def replace_document(
        db: AsyncSession,
        *,
        doc_id: str,
        kb_id: str | None,
        filename: str,
        file_type: str,
        chunks: Sequence[TextChunk],
    ) -> int:
        """写入一个文档的全部切片（同 doc_id 先删后插，保证重建幂等）。"""
        await db.execute(delete(Chunk).where(Chunk.doc_id == doc_id))
        db.add_all(
            [
                Chunk(
                    doc_id=doc_id,
                    kb_id=kb_id,
                    filename=filename,
                    file_type=file_type,
                    chunk_index=chunk.index,
                    content=chunk.content,
                    token_count=chunk.token_count,
                )
                for chunk in chunks
            ]
        )
        await db.commit()
        return len(chunks)

    @staticmethod
    async def list_by_doc(db: AsyncSession, doc_id: str) -> list[Chunk]:
        """按 chunk_index 正序返回某文档的全部切片。"""
        result = await db.execute(
            select(Chunk).where(Chunk.doc_id == doc_id).order_by(Chunk.chunk_index)
        )
        return list(result.scalars().all())

    @staticmethod
    async def delete_by_doc(db: AsyncSession, doc_id: str) -> int:
        """删除某文档的全部切片，返回删除行数。"""
        result = await db.execute(delete(Chunk).where(Chunk.doc_id == doc_id))
        await db.commit()
        return int(result.rowcount or 0)
