from fastapi.testclient import TestClient

from backend.core.config import settings
from backend.main import app


def test_health():
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_chat_requires_api_key(monkeypatch):
    monkeypatch.setattr(settings, "itachi_api_key", "test-key")
    monkeypatch.setattr(settings, "ai_api_key", "")

    with TestClient(app) as client:
        response = client.post(
            "/api/chat",
            json={"message": "Hello"},
            headers={"Authorization": "Bearer test-key"},
        )

    assert response.status_code == 503
    assert "AI_API_KEY" in response.json()["detail"]


def test_chat_requires_authentication(monkeypatch):
    monkeypatch.setattr(settings, "itachi_api_key", "test-key")

    with TestClient(app) as client:
        response = client.post(
            "/api/chat",
            json={"message": "Hello"},
        )

    assert response.status_code == 401


def test_task_api_requires_authentication(monkeypatch):
    monkeypatch.setattr(settings, "itachi_api_key", "test-key")

    with TestClient(app) as client:
        response = client.get("/api/tasks")

    assert response.status_code == 401
