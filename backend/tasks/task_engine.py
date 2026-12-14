import asyncio
import math
from typing import Any, Callable

from backend.tasks.models import TaskRecord, TaskStatus, TaskStep
from backend.tasks.task_store import TaskStore


Handler = Callable[[dict[str, Any]], Any]


class TaskEngine:
    def __init__(self, store: TaskStore):
        self.store = store
        self._worker: asyncio.Task | None = None
        self._stop_event = asyncio.Event()
        self._handlers: dict[str, Handler] = {
            "echo": self._echo,
            "delay": self._delay,
        }

    async def start(self) -> None:
        self._stop_event.clear()
        self._worker = asyncio.create_task(self._run_worker())

    async def stop(self) -> None:
        self._stop_event.set()
        if self._worker is not None:
            await self._worker
            self._worker = None

    async def run_now(self, task_id: str) -> TaskRecord:
        task = self.store.start_attempt(task_id)
        return await self._execute(task)

    async def _run_worker(self) -> None:
        while not self._stop_event.is_set():
            task = self.store.claim_next()
            if task is None:
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=0.25)
                except TimeoutError:
                    continue
                continue
            await self._execute(task)

    async def _execute(self, task: TaskRecord) -> TaskRecord:
        outputs: list[dict[str, Any]] = []
        try:
            for step in task.steps:
                current = self.store.get(task.id)
                if current.status in (
                    TaskStatus.PAUSED,
                    TaskStatus.CANCELLED,
                ):
                    return current
                output = await self._run_step(step)
                outputs.append(
                    {
                        "name": step.name,
                        "output": output,
                        "verified": True,
                    }
                )
            current = self.store.get(task.id)
            if current.status in (
                TaskStatus.PAUSED,
                TaskStatus.CANCELLED,
            ):
                return current
            return self.store.update_status(
                task.id,
                TaskStatus.SUCCEEDED,
                result={"outputs": outputs},
            )
        except Exception as exc:
            return self.store.retry_or_fail(task.id, str(exc))

    async def _run_step(self, step: TaskStep) -> Any:
        handler = self._handlers.get(step.handler)
        if handler is None:
            raise ValueError(f"Unsupported handler: {step.handler}")
        output = await handler(step.parameters)
        if step.verification is not None:
            expected = step.verification.expected
            if step.verification.type == "equals" and output != expected:
                raise ValueError(
                    f"Verification failed: expected {expected!r}, got {output!r}"
                )
            if step.verification.type == "contains":
                if expected not in str(output):
                    raise ValueError(
                        f"Verification failed: {expected!r} not found in {output!r}"
                    )
        return output

    async def _echo(self, parameters: dict[str, Any]) -> str:
        text = parameters.get("text")
        if not isinstance(text, str):
            raise ValueError("echo requires a string 'text'")
        return text

    async def _delay(self, parameters: dict[str, Any]) -> dict[str, float]:
        seconds = parameters.get("seconds", 0)
        if (
            not isinstance(seconds, (int, float))
            or isinstance(seconds, bool)
            or not math.isfinite(seconds)
            or seconds < 0
            or seconds > 60
        ):
            raise ValueError(
                "delay seconds must be a finite number between 0 and 60"
            )
        await asyncio.sleep(seconds)
        return {"slept_seconds": seconds}
