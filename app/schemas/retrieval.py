"""语义检索接口的出入参模型（B-F04）。"""
from pydantic import BaseModel, Field

from app.core.config import settings


class RetrievalSearchRequest(BaseModel):
    """语义检索请求：问题 + Top-K + 可选知识库过滤。"""

    query: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        examples=["公司的年假有几天？"],
        description="用户问题",
    )
    top_k: int = Field(
        default=settings.RETRIEVAL_TOP_K,
        ge=1,
        le=settings.RETRIEVAL_MAX_TOP_K,
        description="返回 Top-K 切片",
    )
    kb_id: str | None = Field(
        default=None, max_length=64, description="按知识库过滤（可选）"
    )


class RetrievalHit(BaseModel):
    """一条检索命中的切片（含溯源元数据与相似度）。"""

    chunk_id: int | None = Field(default=None, examples=[12], description="切片 ID")
    doc_id: str | None = Field(default=None, description="文档 ID")
    kb_id: str | None = Field(default=None, description="所属知识库 ID")
    chunk_index: int | None = Field(default=None, examples=[0], description="文档内切片序号")
    filename: str | None = Field(default=None, examples=["员工手册.pdf"], description="来源文件名")
    content: str = Field(..., description="切片正文")
    score: float = Field(..., examples=[0.8231], description="余弦相似度分数")


class RetrievalSearchResponse(BaseModel):
    """语义检索响应。"""

    query: str = Field(..., description="原始问题")
    top_k: int = Field(..., description="请求的 Top-K")
    result_count: int = Field(..., description="实际命中条数")
    results: list[RetrievalHit] = Field(..., description="Top-K 检索结果（按分数降序）")
