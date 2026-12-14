import json
import re

from pydantic import ValidationError

from backend.core.model_manager import ModelManager
from backend.tasks.models import TaskStep


class TaskPlanner:
    def __init__(self, model_manager: ModelManager | None = None):
        self.model_manager = model_manager or ModelManager()

    async def plan(self, instruction: str) -> list[TaskStep]:
        prompt = (
            "Create a JSON task plan for this instruction. Return only JSON "
            "with a 'steps' array. Each step has name, handler, parameters, "
            "and optional verification. Allowed handlers: echo, delay. "
            "For echo, parameters has text. For delay, parameters has seconds. "
            "Verification has type equals or contains and expected. "
            f"Instruction: {instruction}"
        )
        result = await self.model_manager.generate(prompt, [])
        content = result["content"]
        match = re.search(r"\{.*\}", content, flags=re.DOTALL)
        if match is None:
            raise ValueError("Planner returned no JSON object")
        try:
            payload = json.loads(match.group(0))
            steps = payload["steps"]
            if not 1 <= len(steps) <= 50:
                raise ValueError
            return [TaskStep.model_validate(step) for step in steps]
        except (json.JSONDecodeError, KeyError, TypeError, ValidationError) as exc:
            raise ValueError("Planner returned an invalid task plan") from exc
