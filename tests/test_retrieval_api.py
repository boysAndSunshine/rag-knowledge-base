"""语义检索接口测试（B-F04）：成功路径 + 参数校验 + 上游错误映射。"""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories.vector_repository import VectorStoreError
from app.services import retrieval_service
from app.services.embedding import EmbeddingError
from app.services.retrieval_service import RetrievedChunk

client = TestClient(app)


def test_search_returns_top_k_results(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_search(query, *, top_k, kb_id):  # noqa: ANN001
        return [
            RetrievedChunk(
                chunk_id=11,
                doc_id="doc-1",
                kb_id="kb-1",
                chunk_index=0,
                filename="handbook.md",
                content="年假为每年 10 天。",
                score=0.91,
            ),
            RetrievedChunk(
                chunk_id=12,
                doc_id="doc-2",
                kb_id="kb-1",
                chunk_index=1,
                filename="policy.md",
                content="请假需提前三日申请。",
                score=0.72,
            ),
        ]

    monkeypatch.setattr(retrieval_service, "semantic_search", fake_search)
    resp = client.post(
        "/api/v1/retrieval/search",
        json={"query": "年假几天", "top_k": 2, "kb_id": "kb-1"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["query"] == "年假几天"
    assert body["top_k"] == 2
    assert body["result_count"] == 2
    assert body["results"][0]["chunk_id"] == 11
    assert body["results"][0]["score"] == pytest.approx(0.91)
    assert body["results"][0]["filename"] == "handbook.md"


@pytest.mark.parametrize(
    "payload",
    [
        {"query": ""},
        {"query": "x", "top_k": 0},
        {"query": "x", "top_k": 21},
        {"top_k": 3},
    ],
)
def test_search_validation_returns_422(payload: dict) -> None:
    resp = client.post("/api/v1/retrieval/search", json=payload)
    assert resp.status_code == 422
    assert resp.json()["code"] == 422


def test_search_embedding_failure_returns_502(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_search(*args, **kwargs):  # noqa: ANN002, ANN003
        raise EmbeddingError("embed down")

    monkeypatch.setattr(retrieval_service, "semantic_search", fake_search)
    resp = client.post("/api/v1/retrieval/search", json={"query": "问题"})
    assert resp.status_code == 502
    assert resp.json()["code"] == 502


def test_search_vector_store_failure_returns_503(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_search(*args, **kwargs):  # noqa: ANN002, ANN003
        raise VectorStoreError("qdrant down")

    monkeypatch.setattr(retrieval_service, "semantic_search", fake_search)
    resp = client.post("/api/v1/retrieval/search", json={"query": "问题"})
    assert resp.status_code == 503
    assert resp.json()["code"] == 503


def test_openapi_exposes_retrieval() -> None:
    schema = client.get("/openapi.json").json()
    assert "/api/v1/retrieval/search" in schema["paths"]
    tags = {tag["name"] for tag in schema["tags"]}
    assert "retrieval" in tags
