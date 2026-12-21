"""ORM 模型注册入口：确保 create_all 能发现全部表。"""
from app.models.base import Base
from app.models.chunk import Chunk

__all__ = ["Base", "Chunk"]
