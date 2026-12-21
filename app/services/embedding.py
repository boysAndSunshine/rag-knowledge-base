"""Embedding 服务（B-F03 / B-F04）：OpenAI 兼容端点调用、自动分批、L2 归一化。"""
from __future__ import annotations

import math

import httpx

from app.core.config import settings


class EmbeddingError(RuntimeError):
    """Embedding 调用失败（网络错误 / 非 200 / 响应结构异常 / 维度不符）。"""


def normalize_vector(vector: list[float]) -> list[float]:
    """L2 归一化；零向量原样返回。"""
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return list(vector)
    return [value / norm for value in vector]


class EmbeddingClient:
    """OpenAI 兼容 /embeddings 客户端（默认硅基流动 BAAI/bge-m3，1024 维）。"""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        dim: int | None = None,
        batch_size: int | None = None,
        timeout: float | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = (base_url or settings.EMBEDDING_BASE_URL).rstrip("/")
        self.api_key = api_key if api_key is not None else settings.EMBEDDING_API_KEY
        self.model = model or settings.EMBEDDING_MODEL
        self.dim = dim or settings.EMBEDDING_DIM
        self.batch_size = max(1, batch_size or settings.EMBEDDING_BATCH_SIZE)
        self.timeout = timeout or settings.EMBEDDING_TIMEOUT_SECONDS
        self._transport = transport

    async def _request_batch(
        self, client: httpx.AsyncClient, batch: list[str]
    ) -> list[list[float]]:
        try:
            resp = await client.post(
                f"{self.base_url}/embeddings",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={"model": self.model, "input": batch},
            )
        except httpx.HTTPError as exc:
            raise EmbeddingError(f"Embedding 请求失败：{exc}") from exc
        if resp.status_code != 200:
            raise EmbeddingError(
                f"Embedding 服务返回 {resp.status_code}：{resp.text[:200]}"
            )
        try:
            data = resp.json()["data"]
            vectors = [
                item["embedding"]
                for item in sorted(data, key=lambda item: item.get("index", 0))
            ]
        except (KeyError, TypeError, ValueError) as exc:
            raise EmbeddingError("Embedding 响应结构异常") from exc
        if len(vectors) != len(batch):
            raise EmbeddingError(
                f"Embedding 返回数量不符：期望 {len(batch)}，实际 {len(vectors)}"
            )
        normalized: list[list[float]] = []
        for vector in vectors:
            if len(vector) != self.dim:
                raise EmbeddingError(
                    f"Embedding 维度不符：期望 {self.dim}，实际 {len(vector)}"
                )
            normalized.append(normalize_vector([float(value) for value in vector]))
        return normalized

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """批量向量化（按 batch_size 自动分批；空列表直接返回空）。"""
        if not texts:
            return []
        client_kwargs: dict = {"timeout": self.timeout}
        if self._transport is not None:
            client_kwargs["transport"] = self._transport
        results: list[list[float]] = []
        async with httpx.AsyncClient(**client_kwargs) as client:
            for start in range(0, len(texts), self.batch_size):
                batch = texts[start : start + self.batch_size]
                results.extend(await self._request_batch(client, batch))
        return results


_client: EmbeddingClient | None = None


def get_embedding_client() -> EmbeddingClient:
    """进程级默认客户端。"""
    global _client
    if _client is None:
        _client = EmbeddingClient()
    return _client


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """批量向量化（入库用）。"""
    return await get_embedding_client().embed(texts)


async def embed_query(text: str) -> list[float]:
    """单条问题向量化（检索用）。"""
    vectors = await embed_texts([text])
    if not vectors:
        raise EmbeddingError("Embedding 返回为空")
    return vectors[0]
