"""知识库管理后台接口测试（B-F07）。"""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories.vector_repository import VectorStoreError
from app.services import kb_service
from app.services.embedding import EmbeddingError
from app.services.ingestion_service import IngestionStats

client = TestClient(app)


def test_list_documents(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_list(db, *, kb_id):  # noqa: ANN001, ANN002
        return [
            {
                "doc_id": "d1",
                "kb_id": kb_id,
                "filename": "员工休假与考勤制度.md",
                "file_type": "md",
                "chunk_count": 5,
                "total_tokens": 2800,
                "created_at": datetime(2026, 12, 24, 10, 0, 0),
            }
        ]

    monkeypatch.setattr(kb_service, "list_documents", fake_list)
    resp = client.get("/api/v1/kb/documents", params={"kb_id": "demo-kb"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["document_count"] == 1
    assert body["documents"][0]["filename"] == "员工休假与考勤制度.md"
    assert body["documents"][0]["chunk_count"] == 5


def test_get_document_404(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_get(db, doc_id):  # noqa: ANN001, ANN002
        return None

    monkeypatch.setattr(kb_service, "get_document", fake_get)
    assert client.get("/api/v1/kb/documents/missing").status_code == 404


def test_delete_document(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_delete(db, doc_id):  # noqa: ANN001, ANN002
        return 5

    monkeypatch.setattr(kb_service, "delete_document", fake_delete)
    resp = client.delete("/api/v1/kb/documents/d1")
    assert resp.status_code == 200
    assert resp.json()["deleted_chunks"] == 5


def test_delete_document_404(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_delete(db, doc_id):  # noqa: ANN001, ANN002
        return 0

    monkeypatch.setattr(kb_service, "delete_document", fake_delete)
    assert client.delete("/api/v1/kb/documents/missing").status_code == 404


def test_reindex(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_rebuild(db, **kwargs):  # noqa: ANN001, ANN003
        return IngestionStats(5, 24, 24, "rag_chunks", 1024, recreated=True)

    monkeypatch.setattr(kb_service, "rebuild_index", fake_rebuild)
    resp = client.post("/api/v1/kb/reindex", json={"recreate": True})
    assert resp.status_code == 200
    assert resp.json()["indexed_count"] == 24


def test_reindex_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_embedding_error(*args, **kwargs):  # noqa: ANN002, ANN003
        raise EmbeddingError("down")

    monkeypatch.setattr(kb_service, "rebuild_index", fake_embedding_error)
    assert client.post("/api/v1/kb/reindex", json={}).status_code == 502

    async def fake_vector_error(*args, **kwargs):  # noqa: ANN002, ANN003
        raise VectorStoreError("down")

    monkeypatch.setattr(kb_service, "rebuild_index", fake_vector_error)
    assert client.post("/api/v1/kb/reindex", json={}).status_code == 503


def test_status(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_status(db, *, kb_id):  # noqa: ANN001, ANN002
        return kb_service.KBStatus(
            kb_id=kb_id,
            document_count=5,
            chunk_count=24,
            vector_count=24,
            collection="rag_chunks",
            dim=1024,
            index_ready=True,
            min_score=0.5,
            embedding_model="BAAI/bge-m3",
            llm_model="deepseek-flash",
        )

    monkeypatch.setattr(kb_service, "get_status", fake_status)
    resp = client.get("/api/v1/kb/status", params={"kb_id": "demo-kb"})
    assert resp.status_code == 200
    assert resp.json()["vector_count"] == 24
    assert resp.json()["index_ready"] is True


def test_openapi_exposes_kb() -> None:
    schema = client.get("/openapi.json").json()
    for path in (
        "/api/v1/kb/documents",
        "/api/v1/kb/documents/{doc_id}",
        "/api/v1/kb/reindex",
        "/api/v1/kb/status",
    ):
        assert path in schema["paths"]
    assert "knowledge-base" in {tag["name"] for tag in schema["tags"]}
