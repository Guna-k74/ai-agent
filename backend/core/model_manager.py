import json
from urllib.parse import urlparse

import httpx

from backend.core.config import settings


def _is_external_api_base(api_base: str) -> bool:
    host = (urlparse(api_base).hostname or "").rstrip(".").lower()
    return host not in {"localhost", "127.0.0.1", "::1"}


class ModelManager:
    async def generate(
        self,
        message: str,
        history: list[dict[str, str]],
    ) -> dict[str, str]:
        if not settings.ai_api_key:
            raise ValueError(
                "AI_API_KEY is not configured. Add it to the local .env file."
            )
        if (
            not settings.ai_external_data_consent
            and _is_external_api_base(settings.ai_api_base)
        ):
            raise ValueError(
                "External model use requires AI_EXTERNAL_DATA_CONSENT=true "
                "in the local .env file."
            )

        messages = [
            {
                "role": "system",
                "content": (
                    "You are ITACHI JARVIS, a concise, reliable personal AI "
                    "assistant. Do not claim actions were performed unless "
                    "tool evidence is provided."
                ),
            },
            *history,
            {"role": "user", "content": message},
        ]
        url = f"{settings.ai_api_base.rstrip('/')}/chat/completions"

        try:
            async with httpx.AsyncClient(
                timeout=settings.ai_timeout_seconds,
            ) as client:
                response = await client.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {settings.ai_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": settings.ai_model,
                        "messages": messages,
                        "temperature": 0.2,
                    },
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPError as exc:
            raise RuntimeError(
                f"Cloud model request failed: {exc}"
            ) from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise RuntimeError(
                "Cloud model returned invalid JSON"
            ) from exc

        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(
                "Cloud model returned an invalid response"
            ) from exc

        if not isinstance(content, str):
            raise RuntimeError(
                "Cloud model returned an invalid response"
            )

        return {
            "content": content,
            "model": settings.ai_model,
        }
