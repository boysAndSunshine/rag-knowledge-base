"""带引用问答接口测试（B-F05）：成功路径、拒答路径与上游错误映射。"""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories.vector_repository import VectorStoreError
from app.services import rag_service
from app.services.embedding import EmbeddingError
from app.services.llm_client import LLMError
from app.services.rag_service import RAGAnswer

client = TestClient(app)


def test_rag_answer_returns_citations(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_answer(query, *, top_k, kb_id):  # noqa: ANN001
        return RAGAnswer(
            query=query,
            answer="年假为每年 10 天 [1]。",
            citations=[
                rag_service.Citation(
                    index=1,
                    doc_id="doc-1",
                    kb_id=kb_id,
                    chunk_id=11,
                    chunk_index=0,
                    filename="员工休假与考勤制度.md",
                    content="年假 10 天",
                    score=0.62,
                )
            ],
            hit_count=3,
            top_score=0.62,
            model="deepseek-flash",
        )

    monkeypatch.setattr(rag_service, "answer_question", fake_answer)
    resp = client.post("/api/v1/rag/answer", json={"query": "年假有几天？", "kb_id": "demo-kb"})
    assert resp.status_code == 200
    body = resp.json()
    assert "[1]" in body["answer"]
    assert body["refused"] is False
    assert body["citations"][0]["filename"] == "员工休假与考勤制度.md"
    assert body["hit_count"] == 3


def test_rag_answer_refusal(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_answer(query, *, top_k, kb_id):  # noqa: ANN001
        return RAGAnswer(query=query, answer="无法回答", refused=True, hit_count=2, top_score=0.31)

    monkeypatch.setattr(rag_service, "answer_question", fake_answer)
    resp = client.post("/api/v1/rag/answer", json={"query": "无关问题"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["refused"] is True
    assert body["citations"] == []


@pytest.mark.parametrize(
    "exc, status",
    [(EmbeddingError("embed down"), 502), (LLMError("llm down"), 502), (VectorStoreError("qdrant down"), 503)],
)
def test_rag_answer_upstream_errors(
    monkeypatch: pytest.MonkeyPatch, exc: Exception, status: int
) -> None:
    async def fake_answer(*args, **kwargs):  # noqa: ANN002, ANN003
        raise exc

    monkeypatch.setattr(rag_service, "answer_question", fake_answer)
    resp = client.post("/api/v1/rag/answer", json={"query": "年假"})
    assert resp.status_code == status
    assert resp.json()["code"] == status


def test_rag_answer_validation() -> None:
    assert client.post("/api/v1/rag/answer", json={"query": ""}).status_code == 422
    assert client.post("/api/v1/rag/answer", json={"query": "x", "top_k": 0}).status_code == 422


def test_openapi_exposes_rag() -> None:
    schema = client.get("/openapi.json").json()
    assert "/api/v1/rag/answer" in schema["paths"]
    assert "rag" in {tag["name"] for tag in schema["tags"]}
