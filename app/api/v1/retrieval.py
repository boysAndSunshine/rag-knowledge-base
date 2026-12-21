"""语义检索接口（B-F04）：问题向量化 + Qdrant Top-K。"""
from fastapi import APIRouter, HTTPException

from app.repositories.vector_repository import VectorStoreError
from app.schemas.common import ErrorResponse
from app.schemas.retrieval import RetrievalHit, RetrievalSearchRequest, RetrievalSearchResponse
from app.services import retrieval_service
from app.services.embedding import EmbeddingError

router = APIRouter(tags=["retrieval"])


@router.post(
    "/retrieval/search",
    response_model=RetrievalSearchResponse,
    summary="语义检索 Top-K",
    description="问题向量化（Embedding）→ Qdrant 余弦相似度 Top-K 检索，返回切片正文、分数与溯源元数据；支持 kb_id 过滤。",
    responses={
        502: {"model": ErrorResponse, "description": "Embedding 服务调用失败"},
        503: {"model": ErrorResponse, "description": "向量库不可用"},
        500: {"model": ErrorResponse, "description": "服务内部错误"},
    },
)
async def search(request: RetrievalSearchRequest) -> RetrievalSearchResponse:
    try:
        results = await retrieval_service.semantic_search(
            request.query, top_k=request.top_k, kb_id=request.kb_id
        )
    except EmbeddingError as exc:
        raise HTTPException(status_code=502, detail=f"Embedding 服务不可用：{exc}") from exc
    except VectorStoreError as exc:
        raise HTTPException(status_code=503, detail=f"向量库不可用：{exc}") from exc

    hits = [
        RetrievalHit(
            chunk_id=result.chunk_id,
            doc_id=result.doc_id,
            kb_id=result.kb_id,
            chunk_index=result.chunk_index,
            filename=result.filename,
            content=result.content,
            score=result.score,
        )
        for result in results
    ]
    return RetrievalSearchResponse(
        query=request.query,
        top_k=request.top_k,
        result_count=len(hits),
        results=hits,
    )
