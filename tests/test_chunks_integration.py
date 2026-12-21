"""chunk 表落库集成测试（有 MySQL 时运行；无 MySQL 的 CI 自动跳过）。"""
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app

_SENTENCE = (
    "第{i}条：企业知识库需要把非结构化文档整理成可检索的语义片段，"
    "并在回答时给出可溯源的引用依据。"
)


def _mysql_available() -> bool:
    url = settings.DATABASE_URL.strip()
    if not url or not url.startswith("mysql"):
        return False
    pymysql = pytest.importorskip("pymysql")
    from urllib.parse import urlparse

    sync_url = url.replace("mysql+pymysql://", "mysql://").replace(
        "mysql+aiomysql://", "mysql://"
    )
    parsed = urlparse(sync_url)
    try:
        conn = pymysql.connect(
            host=parsed.hostname or "localhost",
            port=parsed.port or 3306,
            user=parsed.username or "root",
            password=parsed.password or "",
            database=(parsed.path or "").lstrip("/"),
            connect_timeout=1,
        )
        conn.close()
        return True
    except Exception:  # noqa: BLE001
        return False


pytestmark = pytest.mark.skipif(not _mysql_available(), reason="MySQL 不可用，跳过集成测试")


def _cleanup(doc_id: str) -> None:
    import pymysql
    from urllib.parse import urlparse

    sync_url = settings.DATABASE_URL.replace("mysql+pymysql://", "mysql://").replace(
        "mysql+aiomysql://", "mysql://"
    )
    parsed = urlparse(sync_url)
    conn = pymysql.connect(
        host=parsed.hostname or "localhost",
        port=parsed.port or 3306,
        user=parsed.username or "root",
        password=parsed.password or "",
        database=(parsed.path or "").lstrip("/"),
        charset="utf8mb4",
    )
    try:
        with conn.cursor() as cursor:
            cursor.execute("DELETE FROM chunks WHERE doc_id = %s", (doc_id,))
        conn.commit()
    finally:
        conn.close()


def test_upload_parse_persist_and_query_chunks() -> None:
    content = "".join(_SENTENCE.format(i=i) for i in range(1, 61)).encode("utf-8")
    app.dependency_overrides.clear()
    doc_id = ""
    try:
        with TestClient(app) as client:
            resp = client.post(
                "/api/v1/documents/parse",
                files={"file": ("handbook.md", content, "text/markdown")},
                data={"kb_id": "kb-test"},
            )
            assert resp.status_code == 201
            body = resp.json()
            doc_id = body["doc_id"]
            assert body["file_type"] == "md"
            assert body["chunk_count"] >= 2
            assert body["text_length"] > 0
            assert all(400 <= c["token_count"] <= 800 for c in body["chunks"])

            got = client.get(f"/api/v1/documents/{doc_id}/chunks")
            assert got.status_code == 200
            chunks = got.json()
            assert chunks["chunk_count"] == body["chunk_count"]
            assert [c["content"] for c in chunks["chunks"]] == [
                c["content"] for c in body["chunks"]
            ]
    finally:
        if doc_id:
            _cleanup(doc_id)
