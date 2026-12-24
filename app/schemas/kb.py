"""知识库管理后台接口出入参（B-F07）。"""
from datetime import datetime

from pydantic import BaseModel, Field


class DocumentSummary(BaseModel):
    doc_id: str = Field(..., description="文档 ID")
    kb_id: str | None = Field(default=None, description="所属知识库")
    filename: str = Field(..., description="文件名")
    file_type: str = Field(..., description="文件类型")
    chunk_count: int = Field(..., description="切片数")
    total_tokens: int = Field(..., description="估算 token 总数")
    created_at: datetime | None = Field(default=None, description="入库时间")


class DocumentListResponse(BaseModel):
    kb_id: str | None = Field(default=None, description="过滤的知识库")
    document_count: int = Field(..., description="文档数")
    documents: list[DocumentSummary] = Field(..., description="文档列表")


class DocumentDeleteResponse(BaseModel):
    doc_id: str = Field(..., description="已删除文档 ID")
    deleted_chunks: int = Field(..., description="删除的切片数")
    deleted_vectors: bool = Field(default=True, description="是否已同步删除向量点")


class ReindexRequest(BaseModel):
    kb_id: str | None = Field(default=None, max_length=64, description="仅重建该知识库")
    doc_id: str | None = Field(default=None, max_length=64, description="仅重建该文档")
    recreate: bool = Field(default=False, description="全量重建时先删集合再重建")


class ReindexResponse(BaseModel):
    document_count: int = Field(..., description="重建文档数")
    chunk_count: int = Field(..., description="处理切片数")
    indexed_count: int = Field(..., description="写入向量数")
    collection: str = Field(..., description="Qdrant 集合名")
    dim: int = Field(..., description="向量维度")
    recreated: bool = Field(..., description="是否重建集合")


class KBStatusResponse(BaseModel):
    kb_id: str | None = Field(default=None, description="过滤的知识库")
    document_count: int = Field(..., description="文档总数")
    chunk_count: int = Field(..., description="切片总数")
    vector_count: int = Field(..., description="Qdrant 向量点总数")
    collection: str = Field(..., description="Qdrant 集合名")
    dim: int = Field(..., description="向量维度")
    index_ready: bool = Field(..., description="索引是否就绪")
    min_score: float = Field(..., description="回答相关性门禁阈值")
    embedding_model: str = Field(..., description="Embedding 模型")
    llm_model: str = Field(..., description="生成模型")
