"""文档解析与切片接口测试（B-F01 / B-F02）：校验错误 + OpenAPI 契约（不依赖数据库）。"""
import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.main import app
from app.services import document_service


async def _fake_get_db():
    """错误路径不触库：用空 Session 占位，避免依赖本地 MySQL。"""
    yield None


@pytest.fixture
def client():
    app.dependency_overrides[get_db] = _fake_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_parse_unsupported_extension_returns_400(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/documents/parse",
        files={"file": ("photo.png", b"x", "image/png")},
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == 400


def test_parse_empty_file_returns_400(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/documents/parse",
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == 400


def test_parse_invalid_pdf_returns_400(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/documents/parse",
        files={"file": ("broken.pdf", b"not a pdf", "application/pdf")},
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == 400


def test_parse_too_large_returns_413(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import parser

    monkeypatch.setattr(parser.settings, "UPLOAD_MAX_BYTES", 8)
    resp = client.post(
        "/api/v1/documents/parse",
        files={"file": ("big.txt", b"123456789", "text/plain")},
    )
    assert resp.status_code == 413
    assert resp.json()["code"] == 413


def test_get_chunks_not_found_returns_404(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _empty(db, doc_id):  # noqa: ANN001
        return []

    monkeypatch.setattr(document_service, "list_chunks", _empty)
    resp = client.get("/api/v1/documents/no-such-doc/chunks")
    assert resp.status_code == 404
    assert resp.json()["code"] == 404


def test_openapi_exposes_document_endpoints(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    paths = schema["paths"]
    assert "/api/v1/documents/parse" in paths
    assert "/api/v1/documents/{doc_id}/chunks" in paths
    tags = {tag["name"] for tag in schema["tags"]}
    assert "documents" in tags
