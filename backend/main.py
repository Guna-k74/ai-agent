from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.api.chat import router as chat_router
from backend.api.tasks import router as tasks_router
from backend.core.config import settings
from backend.memory.conversation_store import ConversationStore
from backend.tasks.task_engine import TaskEngine
from backend.tasks.task_store import TaskStore


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.store = ConversationStore(settings.database_path)
    app.state.store.initialize()
    app.state.task_store = TaskStore(settings.database_path)
    app.state.task_store.initialize()
    app.state.task_engine = TaskEngine(app.state.task_store)
    await app.state.task_engine.start()
    yield
    await app.state.task_engine.stop()
    app.state.task_store.close()
    app.state.store.close()


app = FastAPI(
    title="ITACHI JARVIS",
    version="1.0.0",
    lifespan=lifespan,
)
app.include_router(chat_router)
app.include_router(tasks_router)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "itachi-jarvis",
        "phase": 2,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host=settings.itachi_host,
        port=settings.itachi_port,
    )
