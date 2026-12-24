"""API v1 路由聚合。"""
from fastapi import APIRouter

from app.api.v1.documents import router as documents_router
from app.api.v1.health import router as health_router
from app.api.v1.knowledge_base import router as kb_router
from app.api.v1.rag import router as rag_router
from app.api.v1.retrieval import router as retrieval_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(documents_router)
api_router.include_router(retrieval_router)
api_router.include_router(rag_router)
api_router.include_router(kb_router)
