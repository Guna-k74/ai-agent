import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any

from backend.tasks.models import (
    TaskCreate,
    TaskEvent,
    TaskRecord,
    TaskStatus,
    TaskStep,
)


class TaskStore:
    def __init__(self, database_path: Path):
        self.database_path = Path(database_path)
        self._lock = Lock()
        self._connection: sqlite3.Connection | None = None

    def initialize(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(
            self.database_path,
            check_same_thread=False,
        )
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                instruction TEXT NOT NULL,
                steps_json TEXT NOT NULL,
                priority INTEGER NOT NULL DEFAULT 0,
                dependencies_json TEXT NOT NULL DEFAULT '[]',
                scheduled_for TEXT,
                max_attempts INTEGER NOT NULL DEFAULT 1,
                attempt_count INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL,
                result_json TEXT,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS task_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                details_json TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE
            )
            """
        )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_tasks_queue "
            "ON tasks(status, scheduled_for, priority DESC, created_at)"
        )
        self._connection.commit()

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def create(self, request: TaskCreate) -> TaskRecord:
        task_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        scheduled_for = request.scheduled_for or now
        if scheduled_for.tzinfo is None:
            scheduled_for = scheduled_for.replace(tzinfo=timezone.utc)
        with self._lock:
            self._connection.execute(
                """
                INSERT INTO tasks (
                    id, instruction, steps_json, priority, dependencies_json,
                    scheduled_for, max_attempts, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    request.instruction,
                    json.dumps([step.model_dump() for step in request.steps]),
                    request.priority,
                    json.dumps(request.dependencies),
                    scheduled_for.isoformat(),
                    request.max_attempts,
                    TaskStatus.QUEUED.value,
                    now.isoformat(),
                    now.isoformat(),
                ),
            )
            self._add_event_unlocked(task_id, "created", {"status": "queued"})
            self._connection.commit()
        return self.get(task_id)

    def get(self, task_id: str) -> TaskRecord:
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
        if row is None:
            raise KeyError(task_id)
        return self._row_to_task(row)

    def list(self, status: TaskStatus | None = None) -> list[TaskRecord]:
        query = "SELECT * FROM tasks"
        parameters: tuple[Any, ...] = ()
        if status is not None:
            query += " WHERE status = ?"
            parameters = (status.value,)
        query += " ORDER BY priority DESC, created_at ASC"
        with self._lock:
            rows = self._connection.execute(query, parameters).fetchall()
        return [self._row_to_task(row) for row in rows]

    def events(self, task_id: str) -> list[TaskEvent]:
        with self._lock:
            rows = self._connection.execute(
                """
                SELECT id, task_id, event_type, details_json, created_at
                FROM task_events WHERE task_id = ? ORDER BY id ASC
                """,
                (task_id,),
            ).fetchall()
        return [
            TaskEvent(
                id=row[0],
                task_id=row[1],
                event_type=row[2],
                details=json.loads(row[3]) if row[3] else None,
                created_at=datetime.fromisoformat(row[4]),
            )
            for row in rows
        ]

    def claim_next(self) -> TaskRecord | None:
        now = datetime.now(timezone.utc).isoformat()
        claimed_id: str | None = None
        with self._lock:
            rows = self._connection.execute(
                """
                SELECT * FROM tasks
                WHERE status = 'queued' AND scheduled_for <= ?
                ORDER BY priority DESC, created_at ASC
                """,
                (now,),
            ).fetchall()
            for row in rows:
                task = self._row_to_task(row)
                dependency_statuses = {
                    dependency: self._connection.execute(
                        "SELECT status FROM tasks WHERE id = ?", (dependency,)
                    ).fetchone()
                    for dependency in task.dependencies
                }
                if any(
                    status is None or status[0] != TaskStatus.SUCCEEDED.value
                    for status in dependency_statuses.values()
                ):
                    failed_dependency = next(
                        (
                            dependency
                            for dependency, status in dependency_statuses.items()
                            if status is not None
                            and status[0] in (
                                TaskStatus.FAILED.value,
                                TaskStatus.CANCELLED.value,
                            )
                        ),
                        None,
                    )
                    if failed_dependency is None and any(
                        status is None
                        for status in dependency_statuses.values()
                    ):
                        failed_dependency = next(
                            dependency
                            for dependency, status in dependency_statuses.items()
                            if status is None
                        )
                    if failed_dependency is not None:
                        self._connection.execute(
                            """
                            UPDATE tasks SET status = 'failed', error = ?,
                            updated_at = ? WHERE id = ?
                            """,
                            (
                                f"Dependency unavailable: {failed_dependency}",
                                now,
                                task.id,
                            ),
                        )
                        self._add_event_unlocked(
                            task.id,
                            "status_changed",
                            {
                                "status": "failed",
                                "error": f"Dependency unavailable: {failed_dependency}",
                            },
                        )
                        self._connection.commit()
                    continue
                self._connection.execute(
                    """
                    UPDATE tasks SET status = 'running', attempt_count = attempt_count + 1,
                    updated_at = ? WHERE id = ?
                    """,
                    (now, task.id),
                )
                self._add_event_unlocked(
                    task.id,
                    "claimed",
                    {"attempt": task.attempt_count + 1},
                )
                self._connection.commit()
                claimed_id = task.id
                break
        if claimed_id is not None:
            return self.get(claimed_id)
        return None

    def start_attempt(self, task_id: str) -> TaskRecord:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if row is None:
                raise KeyError(task_id)
            task = self._row_to_task(row)
            if task.status != TaskStatus.QUEUED:
                raise ValueError("Only queued tasks can be started")
            self._connection.execute(
                """
                UPDATE tasks SET status = 'running',
                attempt_count = attempt_count + 1, updated_at = ?
                WHERE id = ?
                """,
                (now, task_id),
            )
            self._add_event_unlocked(
                task_id,
                "claimed",
                {"attempt": task.attempt_count + 1},
            )
            self._connection.commit()
        return self.get(task_id)

    def update_status(
        self,
        task_id: str,
        status: TaskStatus,
        result: Any = None,
        error: str | None = None,
    ) -> TaskRecord:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._connection.execute(
                """
                UPDATE tasks SET status = ?, result_json = ?, error = ?,
                updated_at = ? WHERE id = ?
                """,
                (
                    status.value,
                    json.dumps(result) if result is not None else None,
                    error,
                    now,
                    task_id,
                ),
            )
            self._add_event_unlocked(
                task_id,
                "status_changed",
                {"status": status.value, "error": error},
            )
            self._connection.commit()
        return self.get(task_id)

    def retry_or_fail(self, task_id: str, error: str) -> TaskRecord:
        task = self.get(task_id)
        if task.attempt_count < task.max_attempts:
            return self.update_status(task_id, TaskStatus.QUEUED, error=error)
        return self.update_status(task_id, TaskStatus.FAILED, error=error)

    def pause(self, task_id: str) -> TaskRecord:
        task = self.get(task_id)
        if task.status not in (TaskStatus.QUEUED, TaskStatus.RUNNING):
            raise ValueError("Only queued or running tasks can be paused")
        return self.update_status(task_id, TaskStatus.PAUSED)

    def resume(self, task_id: str) -> TaskRecord:
        task = self.get(task_id)
        if task.status != TaskStatus.PAUSED:
            raise ValueError("Only paused tasks can be resumed")
        return self.update_status(task_id, TaskStatus.QUEUED)

    def cancel(self, task_id: str) -> TaskRecord:
        task = self.get(task_id)
        if task.status in (TaskStatus.SUCCEEDED, TaskStatus.FAILED):
            raise ValueError("Completed tasks cannot be cancelled")
        return self.update_status(task_id, TaskStatus.CANCELLED)

    def _add_event_unlocked(
        self,
        task_id: str,
        event_type: str,
        details: Any,
    ) -> None:
        self._connection.execute(
            """
            INSERT INTO task_events(task_id, event_type, details_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                task_id,
                event_type,
                json.dumps(details),
                datetime.now(timezone.utc).isoformat(),
            ),
        )

    def _row_to_task(self, row: sqlite3.Row) -> TaskRecord:
        return TaskRecord(
            id=row[0],
            instruction=row[1],
            steps=[TaskStep(**item) for item in json.loads(row[2])],
            priority=row[3],
            dependencies=json.loads(row[4]),
            scheduled_for=(
                datetime.fromisoformat(row[5]) if row[5] else None
            ),
            max_attempts=row[6],
            attempt_count=row[7],
            status=TaskStatus(row[8]),
            result=json.loads(row[9]) if row[9] else None,
            error=row[10],
            created_at=datetime.fromisoformat(row[11]),
            updated_at=datetime.fromisoformat(row[12]),
        )
