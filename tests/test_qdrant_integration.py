"""Qdrant 集成测试：真实 Qdrant 读写 + 入库→检索链路（不可用时自动跳过）。"""
import asyncio
import uuid
from types import SimpleNamespace

import httpx
import pytest
from qdrant_client.models import PointStruct

from app.core.config import settings
from app.repositories.chunk_repository import ChunkRepository
from app.repositories.vector_repository import VectorRepository
from app.services import ingestion_service, retrieval_service


def _qdrant_available() -> bool:
    try:
        resp = httpx.get(f"{settings.QDRANT_URL.rstrip('/')}/readyz", timeout=1.0)
        return resp.status_code == 200
    except Exception:  # noqa: BLE001
        return False


pytestmark = pytest.mark.skipif(not _qdrant_available(), reason="Qdrant 不可用，跳过集成测试")


def test_upsert_filter_search_and_ingestion_pipeline(monkeypatch: pytest.MonkeyPatch) -> None:
    collection = f"pytest_w10_{uuid.uuid4().hex[:8]}"
    repo = VectorRepository(collection=collection, dim=4)

    async def scenario() -> None:
        try:
            await repo.ensure_collection()
            points = [
                PointStruct(
                    id=1,
                    vector=[1.0, 0.0, 0.0, 0.0],
                    payload={
                        "kb_id": "kb-a",
                        "doc_id": "d1",
                        "chunk_id": 1,
                        "chunk_index": 0,
                        "filename": "a.md",
                        "content": "年假 10 天",
                    },
                ),
                PointStruct(
                    id=2,
                    vector=[0.0, 1.0, 0.0, 0.0],
                    payload={
                        "kb_id": "kb-a",
                        "doc_id": "d1",
                        "chunk_id": 2,
                        "chunk_index": 1,
                        "filename": "a.md",
                        "content": "病假需证明",
                    },
                ),
                PointStruct(
                    id=3,
                    vector=[1.0, 0.0, 0.0, 0.0],
                    payload={
                        "kb_id": "kb-b",
                        "doc_id": "d2",
                        "chunk_id": 3,
                        "chunk_index": 0,
                        "filename": "b.md",
                        "content": "其他库内容",
                    },
                ),
            ]
            await repo.upsert(points)
            hits = await repo.search([1.0, 0.0, 0.0, 0.0], top_k=5)
            assert len(hits) == 3
            filtered = await repo.search([1.0, 0.0, 0.0, 0.0], top_k=5, kb_id="kb-a")
            assert len(filtered) == 2
            assert filtered[0].payload["chunk_id"] == 1
            assert all(hit.payload["kb_id"] == "kb-a" for hit in filtered)
            await repo.delete_by_doc("d1")
            assert await repo.count() == 1

            # 入库服务 + 检索服务端到端（mock embedding + 真实 Qdrant）
            chunks = [
                SimpleNamespace(
                    id=10,
                    doc_id="doc-x",
                    kb_id="kb-x",
                    chunk_index=0,
                    content="年假规定：每年十天带薪年假。",
                    filename="handbook.md",
                    file_type="md",
                    token_count=20,
                ),
                SimpleNamespace(
                    id=11,
                    doc_id="doc-x",
                    kb_id="kb-x",
                    chunk_index=1,
                    content="报销流程：提交发票后三个工作日到账。",
                    filename="handbook.md",
                    file_type="md",
                    token_count=20,
                ),
            ]

            async def fake_list(db, *, doc_id=None, kb_id=None):  # noqa: ANN001
                return chunks

            monkeypatch.setattr(ChunkRepository, "list_for_index", fake_list)

            async def fake_embed(texts: list[str]) -> list[list[float]]:
                return [
                    [1.0, 0.0, 0.0, 0.0] if "年假" in text else [0.0, 1.0, 0.0, 0.0]
                    for text in texts
                ]

            stats = await ingestion_service.index_chunks(
                None, vector_repo=repo, embed_fn=fake_embed, recreate=True
            )
            assert stats.document_count == 1
            assert stats.indexed_count == 2
            # 幂等：重复入库点数不增加
            await ingestion_service.index_chunks(
                None, vector_repo=repo, embed_fn=fake_embed
            )
            assert await repo.count() == 2

            async def fake_query_embed(query: str) -> list[float]:
                return [1.0, 0.0, 0.0, 0.0] if "年假" in query else [0.0, 1.0, 0.0, 0.0]

            results = await retrieval_service.semantic_search(
                "年假有几天",
                top_k=2,
                kb_id="kb-x",
                vector_repo=repo,
                embed_fn=fake_query_embed,
            )
            assert results[0].chunk_id == 10
            assert results[0].doc_id == "doc-x"
            assert results[0].content.startswith("年假规定")
            assert results[0].score > 0.9
        finally:
            await repo.drop_collection()
            await repo.close()

    asyncio.run(scenario())
