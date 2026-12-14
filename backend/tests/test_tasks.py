import asyncio
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from backend.tasks.models import TaskCreate, TaskStep, TaskStatus
from backend.tasks.task_engine import TaskEngine
from backend.tasks.task_store import TaskStore


@pytest.fixture
def task_store():
    with tempfile.TemporaryDirectory() as directory:
        store = TaskStore(Path(directory) / "test.db")
        store.initialize()
        yield store
        store.close()


@pytest.mark.asyncio
async def test_task_execution_and_verification(task_store):
    task = task_store.create(
        TaskCreate(
            instruction="Echo a verified value",
            steps=[
                TaskStep(
                    name="Echo",
                    handler="echo",
                    parameters={"text": "ITACHI"},
                    verification={
                        "type": "equals",
                        "expected": "ITACHI",
                    },
                )
            ],
        )
    )

    result = await TaskEngine(task_store).run_now(task.id)

    assert result.status == TaskStatus.SUCCEEDED
    assert result.result["outputs"][0]["output"] == "ITACHI"


@pytest.mark.asyncio
async def test_failed_verification_is_recorded(task_store):
    task = task_store.create(
        TaskCreate(
            instruction="Fail verification",
            steps=[
                TaskStep(
                    name="Echo",
                    handler="echo",
                    parameters={"text": "wrong"},
                    verification={
                        "type": "equals",
                        "expected": "expected",
                    },
                )
            ],
        )
    )

    result = await TaskEngine(task_store).run_now(task.id)

    assert result.status == TaskStatus.FAILED
    assert "Verification failed" in result.error


@pytest.mark.asyncio
async def test_delay_rejects_non_finite_seconds(task_store):
    task = task_store.create(
        TaskCreate(
            instruction="Reject non-finite delay",
            steps=[
                TaskStep(
                    name="Delay",
                    handler="delay",
                    parameters={"seconds": float("nan")},
                )
            ],
        )
    )

    result = await TaskEngine(task_store).run_now(task.id)

    assert result.status == TaskStatus.FAILED
    assert "finite number" in result.error


def test_pause_resume_and_cancel(task_store):
    task = task_store.create(
        TaskCreate(
            instruction="Control task",
            steps=[
                TaskStep(
                    name="Echo",
                    handler="echo",
                    parameters={"text": "ok"},
                )
            ],
        )
    )

    assert task_store.pause(task.id).status == TaskStatus.PAUSED
    assert task_store.resume(task.id).status == TaskStatus.QUEUED
    assert task_store.cancel(task.id).status == TaskStatus.CANCELLED


def test_queue_priority_and_dependencies(task_store):
    low = task_store.create(
        TaskCreate(
            instruction="Low",
            priority=-1,
            steps=[
                TaskStep(name="Echo", handler="echo", parameters={"text": "low"})
            ],
        )
    )
    high = task_store.create(
        TaskCreate(
            instruction="High",
            priority=10,
            steps=[
                TaskStep(name="Echo", handler="echo", parameters={"text": "high"})
            ],
        )
    )

    claimed = task_store.claim_next()
    assert claimed.id == high.id
    task_store.update_status(high.id, TaskStatus.SUCCEEDED)
    assert task_store.claim_next().id == low.id


def test_scheduled_task_waits_until_due(task_store):
    future = datetime.now(timezone.utc) + timedelta(hours=1)
    task_store.create(
        TaskCreate(
            instruction="Later",
            scheduled_for=future,
            steps=[
                TaskStep(name="Echo", handler="echo", parameters={"text": "later"})
            ],
        )
    )

    assert task_store.claim_next() is None


@pytest.mark.asyncio
async def test_background_worker_executes_queued_task(task_store):
    task = task_store.create(
        TaskCreate(
            instruction="Background",
            steps=[
                TaskStep(name="Echo", handler="echo", parameters={"text": "done"})
            ],
        )
    )
    engine = TaskEngine(task_store)
    await engine.start()

    for _ in range(20):
        if task_store.get(task.id).status == TaskStatus.SUCCEEDED:
            break
        await asyncio.sleep(0.05)
    await engine.stop()

    assert task_store.get(task.id).status == TaskStatus.SUCCEEDED
