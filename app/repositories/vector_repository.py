"""Qdrant 向量数据访问（B-F03 写入 / B-F04 检索）。"""
from __future__ import annotations

from typing import Any

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    VectorParams,
)

from app.core.config import settings


class VectorStoreError(RuntimeError):
    """Qdrant 访问失败（连接 / 集合 / 读写异常统一转业务错误）。"""


class VectorRepository:
    """Qdrant 读写封装：不包含业务逻辑，面向接口可替换。"""

    def __init__(
        self,
        *,
        url: str | None = None,
        collection: str | None = None,
        dim: int | None = None,
        client: AsyncQdrantClient | None = None,
    ) -> None:
        self.url = url or settings.QDRANT_URL
        self.collection = collection or settings.QDRANT_COLLECTION
        self.dim = dim or settings.EMBEDDING_DIM
        self._client = client or AsyncQdrantClient(url=self.url)

    @property
    def client(self) -> AsyncQdrantClient:
        return self._client

    async def ensure_collection(self, *, recreate: bool = False) -> None:
        """集合不存在则创建（COSINE 距离）；recreate=True 时先删后建。"""
        try:
            exists = await self._client.collection_exists(self.collection)
            if exists and recreate:
                await self._client.delete_collection(self.collection)
                exists = False
            if not exists:
                await self._client.create_collection(
                    collection_name=self.collection,
                    vectors_config=VectorParams(size=self.dim, distance=Distance.COSINE),
                )
        except Exception as exc:  # noqa: BLE001 - 第三方异常统一转业务错误
            raise VectorStoreError(f"Qdrant 初始化集合失败：{exc}") from exc

    async def upsert(self, points: list[PointStruct]) -> int:
        """写入/更新向量点（point id 用 chunk_id，重复写入幂等）。"""
        if not points:
            return 0
        try:
            await self._client.upsert(
                collection_name=self.collection, points=points, wait=True
            )
        except Exception as exc:  # noqa: BLE001
            raise VectorStoreError(f"Qdrant 写入失败：{exc}") from exc
        return len(points)

    async def search(
        self,
        vector: list[float],
        *,
        top_k: int,
        kb_id: str | None = None,
    ) -> list[Any]:
        """按向量做 Top-K 相似度检索（可选 kb_id 过滤）。"""
        query_filter = None
        if kb_id:
            query_filter = Filter(
                must=[FieldCondition(key="kb_id", match=MatchValue(value=kb_id))]
            )
        try:
            response = await self._client.query_points(
                collection_name=self.collection,
                query=vector,
                limit=top_k,
                query_filter=query_filter,
                with_payload=True,
            )
        except Exception as exc:  # noqa: BLE001
            raise VectorStoreError(f"Qdrant 检索失败：{exc}") from exc
        return list(response.points)

    async def delete_by_doc(self, doc_id: str) -> None:
        """按 doc_id 删除某个文档的全部向量点。"""
        try:
            await self._client.delete(
                collection_name=self.collection,
                points_selector=Filter(
                    must=[FieldCondition(key="doc_id", match=MatchValue(value=doc_id))]
                ),
                wait=True,
            )
        except Exception as exc:  # noqa: BLE001
            raise VectorStoreError(f"Qdrant 删除失败：{exc}") from exc

    async def delete_by_kb(self, kb_id: str) -> None:
        """按 kb_id 删除某个知识库的全部向量点（B-F07 重建索引用）。"""
        try:
            await self._client.delete(
                collection_name=self.collection,
                points_selector=Filter(
                    must=[FieldCondition(key="kb_id", match=MatchValue(value=kb_id))]
                ),
                wait=True,
            )
        except Exception as exc:  # noqa: BLE001
            raise VectorStoreError(f"Qdrant 按知识库删除失败：{exc}") from exc

    async def count(self) -> int:
        """集合内向量点总数；集合尚未创建时返回 0。"""
        try:
            if not await self._client.collection_exists(self.collection):
                return 0
            result = await self._client.count(
                collection_name=self.collection, exact=True
            )
        except Exception as exc:  # noqa: BLE001
            raise VectorStoreError(f"Qdrant 计数失败：{exc}") from exc
        return int(result.count)

    async def drop_collection(self) -> None:
        """删除集合（测试/重建索引用）。"""
        try:
            await self._client.delete_collection(self.collection)
        except Exception:  # noqa: BLE001 - 集合不存在时忽略
            pass

    async def close(self) -> None:
        await self._client.close()


_repository: VectorRepository | None = None


def get_vector_repository() -> VectorRepository:
    """进程级默认仓储单例。"""
    global _repository
    if _repository is None:
        _repository = VectorRepository()
    return _repository


async def close_vector_repository() -> None:
    """释放默认仓储连接（应用关闭时调用）。"""
    global _repository
    if _repository is not None:
        await _repository.close()
        _repository = None
