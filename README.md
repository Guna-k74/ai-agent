# ITACHI JARVIS

ITACHI JARVIS is a modular personal AI assistant. The repository currently
contains:

- Phase 1: FastAPI chat, SQLite conversation memory, and a cloud model adapter.
- Phase 2: a persistent task queue, background worker, priorities,
  dependencies, scheduling, retries, pause/resume/cancel controls, and
  execution history.

## Setup

1. Create a virtual environment.
2. Install dependencies:
   `python -m pip install -r requirements.txt`
3. Copy `.env.example` to `.env`.
4. Set `ITACHI_API_KEY` to a strong local API key.
5. Set `AI_API_KEY` and optionally `AI_API_BASE` and `AI_MODEL`.
6. Set `AI_EXTERNAL_DATA_CONSENT=true` only if the configured model provider
   is external and you consent to sending conversation history and task
   instructions to it.
7. Start the API:
   `python -m backend.main`

The API listens on localhost by default. All `/api` endpoints require
`Authorization: Bearer <ITACHI_API_KEY>`. The health endpoint remains public.
The default model provider is external; conversation history and task
instructions are sent to it only after external-data consent is enabled.

## Task API

Create a task with `POST /api/tasks`. It accepts an instruction, ordered
steps, optional priority/dependencies/schedule, and retry count. Supported
safe handlers are `echo` and `delay`.

Use `GET /api/tasks` for queue history, `GET /api/tasks/{id}` for status,
and `GET /api/tasks/{id}/events` for execution history. Use
`POST /api/tasks/{id}/pause`, `/resume`, `/cancel`, or `/run` for controls.

`POST /api/tasks/plan` asks the configured cloud model to create a
validated plan. The plan can then be submitted to `POST /api/tasks`.

## Test

`python -m pytest -q backend/tests`
