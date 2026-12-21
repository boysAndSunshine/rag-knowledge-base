"""文档解析 → 清洗 → 切片 → 落库 编排服务（B-F01 / B-F02）。"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.chunk_repository import ChunkRepository
from app.services.chunker import TextChunk, chunk_text, estimate_tokens
from app.services.parser import ParsedDocument, parse_document


@dataclass
class DocumentParseResult:
    """一次「解析 + 切片 + 落库」的结果汇总。"""

    doc_id: str
    parsed: ParsedDocument
    total_tokens: int
    chunks: list[TextChunk]


def parse_and_chunk(
    filename: str, content: bytes
) -> tuple[ParsedDocument, list[TextChunk], int]:
    """纯函数：校验 → 解析 → 清洗 → 切片，不触库，便于单测与重复解析稳定性验证。"""
    parsed = parse_document(filename, content)
    chunks = chunk_text(parsed.text)
    return parsed, chunks, estimate_tokens(parsed.text)


async def parse_and_store(
    db: AsyncSession,
    *,
    filename: str,
    content: bytes,
    kb_id: str | None = None,
) -> DocumentParseResult:
    """解析并切片后落 chunks 表，返回 doc_id 与切片结果。"""
    parsed, chunks, total_tokens = parse_and_chunk(filename, content)
    doc_id = uuid.uuid4().hex
    await ChunkRepository.replace_document(
        db,
        doc_id=doc_id,
        kb_id=kb_id,
        filename=parsed.filename,
        file_type=parsed.file_type,
        chunks=chunks,
    )
    return DocumentParseResult(
        doc_id=doc_id, parsed=parsed, total_tokens=total_tokens, chunks=chunks
    )


async def list_chunks(db: AsyncSession, doc_id: str) -> list[TextChunk]:
    """按 doc_id 查询已落库切片，转换为领域对象返回。"""
    rows = await ChunkRepository.list_by_doc(db, doc_id)
    return [
        TextChunk(index=row.chunk_index, content=row.content, token_count=row.token_count)
        for row in rows
    ]
