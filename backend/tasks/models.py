from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class TaskStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Verification(BaseModel):
    type: str = Field(pattern="^(equals|contains)$")
    expected: Any


class TaskStep(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    handler: str = Field(pattern="^(echo|delay)$")
    parameters: dict[str, Any] = Field(default_factory=dict)
    verification: Verification | None = None


class TaskCreate(BaseModel):
    instruction: str = Field(min_length=1, max_length=10000)
    steps: list[TaskStep] = Field(min_length=1, max_length=50)
    priority: int = Field(default=0, ge=-10, le=10)
    dependencies: list[str] = Field(default_factory=list, max_length=50)
    scheduled_for: datetime | None = None
    max_attempts: int = Field(default=1, ge=1, le=5)


class TaskRecord(BaseModel):
    id: str
    instruction: str
    steps: list[TaskStep]
    priority: int
    dependencies: list[str]
    scheduled_for: datetime | None
    max_attempts: int
    attempt_count: int
    status: TaskStatus
    result: Any | None
    error: str | None
    created_at: datetime
    updated_at: datetime


class TaskEvent(BaseModel):
    id: int
    task_id: str
    event_type: str
    details: Any | None
    created_at: datetime
