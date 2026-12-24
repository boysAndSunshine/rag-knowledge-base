"""带引用问答接口的出入参模型（B-F05）。"""
from pydantic import BaseModel, Field

from app.core.config import settings


class RAGAnswerRequest(BaseModel):
    query: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        examples=["年假有几天？"],
        description="用户问题",
    )
    top_k: int = Field(
        default=settings.RETRIEVAL_TOP_K,
        ge=1,
        le=settings.RETRIEVAL_MAX_TOP_K,
        description="检索切片数",
    )
    kb_id: str | None = Field(
        default=None, max_length=64, description="按知识库过滤（可选）"
    )


class CitationItem(BaseModel):
    index: int = Field(..., examples=[1], description="回答中的角标编号 [1]")
    doc_id: str | None = Field(default=None, description="来源文档 ID")
    kb_id: str | None = Field(default=None, description="所属知识库")
    chunk_id: int | None = Field(default=None, description="来源切片 ID")
    chunk_index: int | None = Field(default=None, description="文档内切片序号")
    filename: str | None = Field(default=None, examples=["员工手册.md"], description="来源文件名")
    content: str = Field(..., description="来源切片正文摘录")
    score: float = Field(..., examples=[0.62], description="余弦相似度")


class RAGAnswerResponse(BaseModel):
    query: str = Field(..., description="原始问题")
    answer: str = Field(..., description="带 [1][2] 角标的回答，或拒答文案")
    citations: list[CitationItem] = Field(default_factory=list, description="引用来源清单")
    refused: bool = Field(..., description="是否因无依据触发兜底拒答")
    hit_count: int = Field(..., description="检索命中数")
    top_score: float = Field(..., description="最高相似度分数")
    citation_repaired: bool = Field(
        default=False, description="模型漏标时是否由服务端补挂 [1]"
    )
    model: str = Field(..., description="生成模型名")
