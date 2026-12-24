"""知识库管理后台接口（B-F07）：文档 CRUD、重建索引与状态展示。"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.repositories.vector_repository import VectorStoreError
from app.schemas.common import ErrorResponse
from app.schemas.kb import (
    DocumentDeleteResponse,
    DocumentListResponse,
    DocumentSummary,
    KBStatusResponse,
    ReindexRequest,
    ReindexResponse,
)
from app.services import kb_service
from app.services.embedding import EmbeddingError

router = APIRouter(tags=["knowledge-base"])

_ERRORS = {
    404: {"model": ErrorResponse, "description": "文档不存在"},
    502: {"model": ErrorResponse, "description": "Embedding 服务不可用"},
    503: {"model": ErrorResponse, "description": "向量库不可用"},
}


@router.get(
    "/kb/documents",
    response_model=DocumentListResponse,
    summary="文档列表",
    description="按 doc_id 聚合 chunks 表，返回文档清单及切片统计；支持 kb_id 过滤。",
)
async def list_documents(
    kb_id: str | None = Query(default=None, max_length=64, description="知识库过滤"),
    db: AsyncSession = Depends(get_db),
) -> DocumentListResponse:
    docs = await kb_service.list_documents(db, kb_id=kb_id)
    return DocumentListResponse(
        kb_id=kb_id,
        document_count=len(docs),
        documents=[DocumentSummary(**doc) for doc in docs],
    )


@router.get(
    "/kb/documents/{doc_id}",
    response_model=DocumentSummary,
    summary="文档详情",
    responses=_ERRORS,
)
async def get_document(doc_id: str, db: AsyncSession = Depends(get_db)) -> DocumentSummary:
    doc = await kb_service.get_document(db, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    return DocumentSummary(**doc)


@router.delete(
    "/kb/documents/{doc_id}",
    response_model=DocumentDeleteResponse,
    summary="删除文档",
    description="同步删除 chunks 表记录与 Qdrant 向量点，避免索引残留。",
    responses=_ERRORS,
)
async def delete_document(doc_id: str, db: AsyncSession = Depends(get_db)) -> DocumentDeleteResponse:
    try:
        deleted = await kb_service.delete_document(db, doc_id)
    except VectorStoreError as exc:
        raise HTTPException(status_code=503, detail=f"向量库不可用：{exc}") from exc
    if deleted == 0:
        raise HTTPException(status_code=404, detail="文档不存在")
    return DocumentDeleteResponse(doc_id=doc_id, deleted_chunks=deleted)


@router.post(
    "/kb/reindex",
    response_model=ReindexResponse,
    summary="重建索引",
    description="按 kb_id / doc_id 范围或全量重建 Qdrant 向量索引；重复执行幂等（point id = chunk_id）。",
    responses=_ERRORS,
)
async def reindex(
    request: ReindexRequest, db: AsyncSession = Depends(get_db)
) -> ReindexResponse:
    try:
        stats = await kb_service.rebuild_index(
            db,
            kb_id=request.kb_id,
            doc_id=request.doc_id,
            recreate=request.recreate,
        )
    except EmbeddingError as exc:
        raise HTTPException(status_code=502, detail=f"Embedding 服务不可用：{exc}") from exc
    except VectorStoreError as exc:
        raise HTTPException(status_code=503, detail=f"向量库不可用：{exc}") from exc
    return ReindexResponse(**stats.as_dict())


@router.get(
    "/kb/status",
    response_model=KBStatusResponse,
    summary="知识库状态总览",
    description="展示文档数、切片数、向量数、索引集合与回答门禁阈值。",
    responses=_ERRORS,
)
async def get_status(
    kb_id: str | None = Query(default=None, max_length=64, description="知识库过滤"),
    db: AsyncSession = Depends(get_db),
) -> KBStatusResponse:
    try:
        status = await kb_service.get_status(db, kb_id=kb_id)
    except VectorStoreError as exc:
        raise HTTPException(status_code=503, detail=f"向量库不可用：{exc}") from exc
    return KBStatusResponse(**status.__dict__)
