"""知识库管理服务测试（B-F07）：删除、重建索引范围隔离与状态统计（不触外部）。"""
import asyncio
from types import SimpleNamespace

from app.core.config import settings
from app.services import kb_service
from app.services.ingestion_service import IngestionStats


class FakeVectorRepo:
    collection = "rag_chunks"
    dim = 1024

    def __init__(self, count: int = 0) -> None:
        self._count = count
        self.deleted_docs: list[str] = []
        self.deleted_kbs: list[str] = []
        self.ensured: list[bool] = []

    async def delete_by_doc(self, doc_id: str) -> None:
        self.deleted_docs.append(doc_id)

    async def delete_by_kb(self, kb_id: str) -> None:
        self.deleted_kbs.append(kb_id)

    async def ensure_collection(self, *, recreate: bool = False) -> None:
        self.ensured.append(recreate)

    async def count(self) -> int:
        return self._count


def test_rebuild_index_full_recreate() -> None:
    db = object()
    repo = FakeVectorRepo()
    calls: list[dict] = []

    async def fake_index(*args, **kwargs):  # noqa: ANN002, ANN003
        calls.append(kwargs)
        return IngestionStats(5, 24, 24, "rag_chunks", 1024, recreated=kwargs["recreate"])

    stats = asyncio.run(
        kb_service.rebuild_index(db, recreate=True, vector_repo=repo, index_fn=fake_index)  # type: ignore[arg-type]
    )
    assert stats.recreated is True
    assert stats.indexed_count == 24
    assert calls[0]["recreate"] is True
    assert repo.deleted_kbs == []


def test_rebuild_index_scoped_does_not_drop_other_kbs() -> None:
    db = object()
    repo = FakeVectorRepo()
    calls: list[dict] = []

    async def fake_index(*args, **kwargs):  # noqa: ANN002, ANN003
        calls.append(kwargs)
        return IngestionStats(1, 4, 4, "rag_chunks", 1024, recreated=False)

    stats = asyncio.run(
        kb_service.rebuild_index(
            db, kb_id="demo-kb", recreate=True, vector_repo=repo, index_fn=fake_index  # type: ignore[arg-type]
        )
    )
    assert stats.recreated is False
    assert repo.deleted_kbs == ["demo-kb"]
    assert calls[0]["recreate"] is False
    assert calls[0]["kb_id"] == "demo-kb"


def test_get_status(monkeypatch) -> None:  # noqa: ANN001
    async def fake_list(db, *, kb_id):  # noqa: ANN001, ANN002
        return [
            {"doc_id": "d1", "chunk_count": 4},
            {"doc_id": "d2", "chunk_count": 6},
        ]

    monkeypatch.setattr(kb_service, "list_documents", fake_list)
    status = asyncio.run(
        kb_service.get_status(object(), kb_id="demo-kb", vector_repo=FakeVectorRepo(10))  # type: ignore[arg-type]
    )
    assert status.document_count == 2
    assert status.chunk_count == 10
    assert status.vector_count == 10
    assert status.index_ready is True
    assert status.min_score == settings.RAG_MIN_SCORE


def test_delete_document_removes_vectors_and_chunks(monkeypatch) -> None:  # noqa: ANN001
    doc = SimpleNamespace(doc_id="d1")
    monkeypatch.setattr(kb_service, "get_document", lambda db, doc_id: asyncio.sleep(0, result=doc))

    async def fake_delete_chunks(db, doc_id):  # noqa: ANN001, ANN002
        return 4

    monkeypatch.setattr(kb_service.ChunkRepository, "delete_by_doc", fake_delete_chunks)
    repo = FakeVectorRepo()
    deleted = asyncio.run(kb_service.delete_document(object(), "d1", vector_repo=repo))  # type: ignore[arg-type]
    assert deleted == 4
    assert repo.deleted_docs == ["d1"]


def test_delete_document_missing_returns_zero(monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(kb_service, "get_document", lambda db, doc_id: asyncio.sleep(0, result=None))
    repo = FakeVectorRepo()
    assert asyncio.run(kb_service.delete_document(object(), "none", vector_repo=repo)) == 0  # type: ignore[arg-type]
    assert repo.deleted_docs == []
