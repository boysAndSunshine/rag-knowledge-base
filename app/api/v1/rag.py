"""带引用问答接口（B-F05）。"""
from fastapi import APIRouter, HTTPException

from app.repositories.vector_repository import VectorStoreError
from app.schemas.common import ErrorResponse
from app.schemas.rag import CitationItem, RAGAnswerRequest, RAGAnswerResponse
from app.services import rag_service
from app.services.embedding import EmbeddingError
from app.services.llm_client import LLMError

router = APIRouter(tags=["rag"])


@router.post(
    "/rag/answer",
    response_model=RAGAnswerResponse,
    summary="带引用回答（RAG 问答闭环）",
    description="检索 Top-K → 相关性门禁 → 组装带来源编号的 Prompt → 生成带 [1][2] 角标的回答；无依据时直接拒答，不编造。",
    responses={
        422: {"model": ErrorResponse, "description": "参数校验失败"},
        502: {"model": ErrorResponse, "description": "Embedding 或大模型服务不可用"},
        503: {"model": ErrorResponse, "description": "向量库不可用"},
    },
)
async def answer(request: RAGAnswerRequest) -> RAGAnswerResponse:
    try:
        result = await rag_service.answer_question(
            request.query, top_k=request.top_k, kb_id=request.kb_id
        )
    except EmbeddingError as exc:
        raise HTTPException(status_code=502, detail=f"Embedding 服务不可用：{exc}") from exc
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=f"大模型服务不可用：{exc}") from exc
    except VectorStoreError as exc:
        raise HTTPException(status_code=503, detail=f"向量库不可用：{exc}") from exc

    return RAGAnswerResponse(
        query=result.query,
        answer=result.answer,
        citations=[CitationItem(**c.__dict__) for c in result.citations],
        refused=result.refused,
        hit_count=result.hit_count,
        top_score=result.top_score,
        citation_repaired=result.citation_repaired,
        model=result.model,
    )
