from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.api.auth import require_api_key
from backend.core.model_manager import ModelManager


router = APIRouter(
    prefix="/api",
    tags=["chat"],
    dependencies=[Depends(require_api_key)],
)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    conversation_id: str | None = Field(default=None, max_length=128)


class ChatResponse(BaseModel):
    conversation_id: str
    response: str
    model: str


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, http_request: Request):
    store = http_request.app.state.store
    conversation_id = store.ensure_conversation(request.conversation_id)
    history = store.get_messages(conversation_id)

    try:
        result = await ModelManager().generate(
            request.message,
            history,
        )
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    store.add_message(conversation_id, "user", request.message)
    store.add_message(conversation_id, "assistant", result["content"])

    return ChatResponse(
        conversation_id=conversation_id,
        response=result["content"],
        model=result["model"],
    )
