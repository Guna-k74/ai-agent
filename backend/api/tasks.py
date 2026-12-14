from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.api.auth import require_api_key
from backend.tasks.models import TaskCreate, TaskStatus
from backend.tasks.planner import TaskPlanner


router = APIRouter(
    prefix="/api/tasks",
    tags=["tasks"],
    dependencies=[Depends(require_api_key)],
)


class PlanRequest(BaseModel):
    instruction: str = Field(min_length=1, max_length=10000)


@router.post("/plan")
async def plan(request: PlanRequest):
    try:
        steps = await TaskPlanner().plan(request.instruction)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"steps": [step.model_dump() for step in steps]}


@router.post("")
def create(request: TaskCreate, http_request: Request):
    return http_request.app.state.task_store.create(request)


@router.get("")
def list_tasks(http_request: Request, status: TaskStatus | None = None):
    return http_request.app.state.task_store.list(status)


@router.get("/{task_id}")
def get_task(task_id: str, http_request: Request):
    try:
        return http_request.app.state.task_store.get(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Task not found") from exc


@router.get("/{task_id}/events")
def task_events(task_id: str, http_request: Request):
    return http_request.app.state.task_store.events(task_id)


@router.post("/{task_id}/run")
async def run_task(task_id: str, http_request: Request):
    try:
        return await http_request.app.state.task_engine.run_now(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Task not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{task_id}/pause")
def pause_task(task_id: str, http_request: Request):
    try:
        return http_request.app.state.task_store.pause(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Task not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{task_id}/resume")
def resume_task(task_id: str, http_request: Request):
    try:
        return http_request.app.state.task_store.resume(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Task not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{task_id}/cancel")
def cancel_task(task_id: str, http_request: Request):
    try:
        return http_request.app.state.task_store.cancel(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Task not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
