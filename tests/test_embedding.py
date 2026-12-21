"""Embedding 客户端测试（B-F03 / B-F04）：请求结构、分批、归一化、错误处理。"""
import json

import httpx
import pytest

from app.services.embedding import EmbeddingClient, EmbeddingError, normalize_vector


def _transport(calls, *, dim=4, fail=False, bad_dim=False):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body)
        if fail:
            return httpx.Response(500, text="upstream error")
        data = [
            {"index": i, "embedding": [float(i + 1)] * (dim + 1 if bad_dim else dim)}
            for i, _ in enumerate(body["input"])
        ]
        return httpx.Response(200, json={"data": data})

    return httpx.MockTransport(handler)


def test_embed_normalizes_and_batches() -> None:
    calls: list[dict] = []
    client = EmbeddingClient(
        base_url="http://embed.test/v1",
        api_key="test-key",
        model="test-model",
        dim=4,
        batch_size=2,
        transport=_transport(calls, dim=4),
    )
    vectors = __import__("asyncio").run(client.embed(["a", "b", "c"]))
    assert len(vectors) == 3
    assert [len(v) for v in vectors] == [4, 4, 4]
    for vec in vectors:
        norm = sum(x * x for x in vec) ** 0.5
        assert abs(norm - 1.0) < 1e-6
    # 3 条文本按 batch_size=2 分两批请求
    assert [len(call["input"]) for call in calls] == [2, 1]
    assert calls[0]["model"] == "test-model"


def test_embed_empty_returns_empty_without_request() -> None:
    calls: list[dict] = []
    client = EmbeddingClient(dim=4, transport=_transport(calls))
    assert __import__("asyncio").run(client.embed([])) == []
    assert calls == []


def test_embed_http_error_raises() -> None:
    calls: list[dict] = []
    client = EmbeddingClient(dim=4, transport=_transport(calls, fail=True))
    with pytest.raises(EmbeddingError):
        __import__("asyncio").run(client.embed(["x"]))


def test_embed_dim_mismatch_raises() -> None:
    calls: list[dict] = []
    client = EmbeddingClient(dim=4, transport=_transport(calls, dim=4, bad_dim=True))
    with pytest.raises(EmbeddingError, match="维度"):
        __import__("asyncio").run(client.embed(["x"]))


def test_normalize_vector_handles_zero() -> None:
    assert normalize_vector([0.0, 0.0]) == [0.0, 0.0]
    assert normalize_vector([3.0, 4.0]) == [0.6, 0.8]
