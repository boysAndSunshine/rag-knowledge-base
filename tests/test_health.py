"""B 仓库最小冒烟测试：/health 与统一错误响应。"""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_ok() -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["version"]


def test_not_found_unified_error() -> None:
    resp = client.get("/no-such-route")
    assert resp.status_code == 404
    assert resp.json()["code"] == 404
