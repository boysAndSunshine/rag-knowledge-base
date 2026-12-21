"""文档解析与切片接口（B-F01 / B-F02）。"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.common import ErrorResponse
from app.schemas.document import ChunkItem, ChunkListResponse, DocumentParseResponse
from app.services import document_service
from app.services.parser import (
    FileEmptyError,
    FileExtractionError,
    FileTooLargeError,
    UnsupportedFileTypeError,
)

router = APIRouter(tags=["documents"])

_PARSE_ERROR_RESPONSES = {
    400: {"model": ErrorResponse, "description": "文件类型不支持 / 空文件 / 文本抽取失败"},
    413: {"model": ErrorResponse, "description": "文件超过大小上限"},
    500: {"model": ErrorResponse, "description": "服务内部错误"},
}


def _to_items(chunks) -> list[ChunkItem]:
    return [
        ChunkItem(index=chunk.index, token_count=chunk.token_count, content=chunk.content)
        for chunk in chunks
    ]


@router.post(
    "/documents/parse",
    response_model=DocumentParseResponse,
    status_code=201,
    summary="上传文档并解析切片",
    description="支持 PDF / Word(docx) / TXT / MD：校验 → 抽取文本 → 清洗 → 语义边界切片（400~800 token，overlap 50~100）→ 写入 chunks 表。",
    responses=_PARSE_ERROR_RESPONSES,
)
async def parse_document(
    file: UploadFile = File(..., description="PDF / Word(docx) / TXT / MD 文件"),
    kb_id: str | None = Form(default=None, description="知识库 ID（可选，W12 归属校验用）"),
    db: AsyncSession = Depends(get_db),
) -> DocumentParseResponse:
    content = await file.read()
    try:
        result = await document_service.parse_and_store(
            db,
            filename=file.filename or "unnamed",
            content=content,
            kb_id=kb_id,
        )
    except (UnsupportedFileTypeError, FileEmptyError, FileExtractionError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc

    parsed = result.parsed
    return DocumentParseResponse(
        doc_id=result.doc_id,
        filename=parsed.filename,
        file_type=parsed.file_type,
        text_length=parsed.clean_length,
        total_tokens=result.total_tokens,
        chunk_count=len(result.chunks),
        chunks=_to_items(result.chunks),
    )


@router.get(
    "/documents/{doc_id}/chunks",
    response_model=ChunkListResponse,
    summary="查询文档切片",
    description="按 doc_id 返回已落库的全部切片（chunk_index 正序）。",
    responses={
        404: {"model": ErrorResponse, "description": "文档切片不存在"},
        500: {"model": ErrorResponse, "description": "服务内部错误"},
    },
)
async def get_document_chunks(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
) -> ChunkListResponse:
    chunks = await document_service.list_chunks(db, doc_id)
    if not chunks:
        raise HTTPException(status_code=404, detail="文档切片不存在")
    items = _to_items(chunks)
    return ChunkListResponse(doc_id=doc_id, chunk_count=len(items), chunks=items)
