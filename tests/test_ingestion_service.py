"""入库服务测试（B-F03）：payload 组装、doc/kb 过滤、重建与幂等逻辑（不触外部）。"""
import asyncio
from types import SimpleNamespace

import pytest

from app.repositories.chunk_repository import ChunkRepository
from app.services import ingestion_service
from app.services.embedding import EmbeddingError


class FakeVectorRepo:
    collection = "test_collection"
    dim = 4

    def __init__(self) -> None:
        self.ensured: list[bool] = []
        self.deleted_docs: list[str] = []
        self.points: list = []

    async def ensure_collection(self, *, recreate: bool = False) -> None:
        self.ensured.append(recreate)

    async def delete_by_doc(self, doc_id: str) -> None:
        self.deleted_docs.append(doc_id)

    async def upsert(self, points) -> int:  # noqa: ANN001
        self.points.extend(points)
        return len(points)


def _chunk(cid: int, doc_id: str, index: int, content: str, kb_id: str = "kb-1"):
    return SimpleNamespace(
        id=cid,
        doc_id=doc_id,
        kb_id=kb_id,
        chunk_index=index,
        content=content,
        filename="handbook.md",
        file_type="md",
        token_count=100,
    )


async def _fake_embed(texts: list[str]) -> list[list[float]]:
    return [[1.0, 0.0, 0.0, 0.0] for _ in texts]


def test_index_chunks_builds_points_with_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    chunks = [_chunk(1, "doc-1", 0, "切片一"), _chunk(2, "doc-1", 1, "切片二")]
    captured: dict = {}

    async def fake_list(db, *, doc_id=None, kb_id=None):  # noqa: ANN001
        captured["filters"] = (doc_id, kb_id)
        return chunks

    monkeypatch.setattr(ChunkRepository, "list_for_index", fake_list)
    repo = FakeVectorRepo()
    stats = asyncio.run(
        ingestion_service.index_chunks(
            None, doc_id="doc-1", vector_repo=repo, embed_fn=_fake_embed
        )
    )
    assert captured["filters"] == ("doc-1", None)
    assert stats.document_count == 1
    assert stats.chunk_count == 2
    assert stats.indexed_count == 2
    assert repo.ensured == [False]
    assert repo.deleted_docs == ["doc-1"]
    assert [p.id for p in repo.points] == [1, 2]
    payload = repo.points[0].payload
    for key in (
        "chunk_id",
        "doc_id",
        "kb_id",
        "chunk_index",
        "content",
        "filename",
        "file_type",
        "token_count",
        "page",
    ):
        assert key in payload
    assert payload["content"] == "切片一"
    assert payload["doc_id"] == "doc-1"


def test_index_chunks_recreate_skips_doc_delete(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_list(db, *, doc_id=None, kb_id=None):  # noqa: ANN001
        return [_chunk(1, "doc-1", 0, "切片一")]

    monkeypatch.setattr(ChunkRepository, "list_for_index", fake_list)
    repo = FakeVectorRepo()
    stats = asyncio.run(
        ingestion_service.index_chunks(
            None, recreate=True, vector_repo=repo, embed_fn=_fake_embed
        )
    )
    assert repo.ensured == [True]
    assert repo.deleted_docs == []
    assert stats.recreated is True


def test_index_chunks_empty_table(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_list(db, *, doc_id=None, kb_id=None):  # noqa: ANN001
        return []

    monkeypatch.setattr(ChunkRepository, "list_for_index", fake_list)
    repo = FakeVectorRepo()
    stats = asyncio.run(
        ingestion_service.index_chunks(None, vector_repo=repo, embed_fn=_fake_embed)
    )
    assert stats.chunk_count == 0
    assert repo.points == []
    assert repo.ensured == [False]


def test_index_chunks_vector_count_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_list(db, *, doc_id=None, kb_id=None):  # noqa: ANN001
        return [_chunk(1, "doc-1", 0, "a"), _chunk(2, "doc-1", 1, "b")]

    async def bad_embed(texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0]]

    monkeypatch.setattr(ChunkRepository, "list_for_index", fake_list)
    repo = FakeVectorRepo()
    with pytest.raises(EmbeddingError):
        asyncio.run(
            ingestion_service.index_chunks(None, vector_repo=repo, embed_fn=bad_embed)
        )
