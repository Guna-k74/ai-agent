import json

import pytest

from backend.core.config import settings
from backend.core.model_manager import ModelManager


class FakeResponse:
    def __init__(self, payload=None, error=None):
        self.payload = payload
        self.error = error

    def raise_for_status(self) -> None:
        return None

    def json(self):
        if self.error is not None:
            raise self.error
        return self.payload


class FakeAsyncClient:
    response: FakeResponse

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return None

    async def post(self, *args, **kwargs):
        return self.response


@pytest.mark.asyncio
async def test_external_model_requires_consent(monkeypatch):
    monkeypatch.setattr(settings, "ai_api_key", "test-key")
    monkeypatch.setattr(settings, "ai_api_base", "https://api.openai.com/v1")
    monkeypatch.setattr(settings, "ai_external_data_consent", False)

    with pytest.raises(ValueError, match="AI_EXTERNAL_DATA_CONSENT"):
        await ModelManager().generate("Hello", [])


@pytest.mark.asyncio
async def test_invalid_json_response_is_reported(monkeypatch):
    monkeypatch.setattr(settings, "ai_api_key", "test-key")
    monkeypatch.setattr(settings, "ai_api_base", "http://127.0.0.1:11434/v1")
    monkeypatch.setattr(settings, "ai_external_data_consent", False)
    FakeAsyncClient.response = FakeResponse(
        error=json.JSONDecodeError("invalid", "", 0)
    )
    monkeypatch.setattr("backend.core.model_manager.httpx.AsyncClient", FakeAsyncClient)

    with pytest.raises(RuntimeError, match="invalid JSON"):
        await ModelManager().generate("Hello", [])


@pytest.mark.asyncio
async def test_non_string_model_content_is_reported(monkeypatch):
    monkeypatch.setattr(settings, "ai_api_key", "test-key")
    monkeypatch.setattr(settings, "ai_api_base", "http://localhost:11434/v1")
    monkeypatch.setattr(settings, "ai_external_data_consent", False)
    FakeAsyncClient.response = FakeResponse(
        payload={"choices": [{"message": {"content": 123}}]}
    )
    monkeypatch.setattr("backend.core.model_manager.httpx.AsyncClient", FakeAsyncClient)

    with pytest.raises(RuntimeError, match="invalid response"):
        await ModelManager().generate("Hello", [])
