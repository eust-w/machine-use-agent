"""The MUA agent loop: perceive -> plan -> guard -> execute -> verify."""

from __future__ import annotations

from typing import Callable

from .executor import Executor
from .perception import Perception
from .planner import Planner
from .schema import ActionType, StepRecord, TaskRun


class AgentLoop:
    """Runs a task until completion, abort, failure, or step limit."""

    def __init__(
        self,
        perception: Perception,
        planner: Planner,
        executor: Executor,
        max_steps: int = 25,
        max_consecutive_failures: int = 3,
        on_step: Callable[[StepRecord], None] | None = None,
    ):
        self.perception = perception
        self.planner = planner
        self.executor = executor
        self.max_steps = max_steps
        self.max_consecutive_failures = max_consecutive_failures
        self.on_step = on_step

    def run(self, task: str) -> TaskRun:
        run = TaskRun(task=task, status="max_steps")
        consecutive_failures = 0

        for step in range(1, self.max_steps + 1):
            try:
                observation = self.perception.observe(step)
            except Exception as exc:  # noqa: BLE001
                run.status = "failed"
                run.reason = f"perception error: {exc}"
                break

            try:
                action = self.planner.plan(task, observation, run.records)
            except Exception as exc:  # noqa: BLE001
                run.status = "failed"
                run.reason = f"planner error: {exc}"
                break

            result = self.executor.execute(action, observation)
            record = StepRecord(
                step=step,
                action=action,
                result=result,
                observation=observation,
            )
            run.records.append(record)
            if self.on_step is not None:
                self.on_step(record)

            if action.type == ActionType.DONE and result.success:
                run.status = "success"
                run.reason = result.message or "done"
                break

            if action.type == ActionType.ABORT or result.status == "aborted":
                run.status = "aborted"
                run.reason = result.message or "aborted by planner"
                break

            if not result.success:
                consecutive_failures += 1
                if consecutive_failures >= self.max_consecutive_failures:
                    run.status = "failed"
                    run.reason = f"too many consecutive failures: {result.message}"
                    break
            else:
                consecutive_failures = 0

        return run
