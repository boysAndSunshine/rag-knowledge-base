"""切片表模型（B-F02 / W9）：doc_id + chunk_index 唯一，正文为清洗后切片文本。"""
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Chunk(Base):
    """chunks 表：一次解析 + 切片产生的 chunk 集合，归属同一 doc_id。"""

    __tablename__ = "chunks"
    __table_args__ = (
        UniqueConstraint("doc_id", "chunk_index", name="uq_chunks_doc_index"),
    )

    # MySQL 用 BIGINT；SQLite 用 INTEGER 才能自增（本地无 Docker 时验证用）
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer(), "sqlite"), primary_key=True, autoincrement=True
    )
    doc_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True, comment="文档 ID（uuid hex）")
    kb_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True, comment="所属知识库 ID（W12 归属校验）")
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(16), nullable=False, comment="pdf / docx / txt / md")
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False, comment="文档内切片序号，从 0 开始")
    content: Mapped[str] = mapped_column(Text().with_variant(LONGTEXT(), "mysql"), nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, comment="估算 token 数")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
