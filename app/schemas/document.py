"""文档解析与切片接口的出入参模型（B-F01 / B-F02）。"""
from pydantic import BaseModel, Field


class ChunkItem(BaseModel):
    """单个切片。"""

    index: int = Field(..., examples=[0], description="文档内切片序号（从 0 开始）")
    token_count: int = Field(..., examples=[612], description="估算 token 数")
    content: str = Field(..., description="切片正文（含 overlap）")


class DocumentParseResponse(BaseModel):
    """文档上传 → 解析 → 清洗 → 切片 → 落库 的结果。"""

    doc_id: str = Field(..., examples=["9f1c..."], description="文档 ID（uuid hex）")
    filename: str = Field(..., examples=["员工手册.pdf"], description="原始文件名")
    file_type: str = Field(..., examples=["pdf"], description="文件类型：pdf / docx / txt / md")
    text_length: int = Field(..., examples=[8421], description="清洗后正文字符数")
    total_tokens: int = Field(..., examples=[5210], description="清洗后正文估算 token 总数")
    chunk_count: int = Field(..., examples=[8], description="切片数量")
    chunks: list[ChunkItem] = Field(..., description="切片列表（按序号正序）")


class ChunkListResponse(BaseModel):
    """按 doc_id 查询切片列表的响应。"""

    doc_id: str = Field(..., description="文档 ID")
    chunk_count: int = Field(..., description="切片数量")
    chunks: list[ChunkItem] = Field(..., description="切片列表（按序号正序）")
