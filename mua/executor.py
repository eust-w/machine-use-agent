"""Executors: turn actions into machine operations, wrapped by the safety gate."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Protocol

from .safety import SafetyDecision, SafetyGate
from .schema import Action, ActionType, ExecutionResult, Observation


class Executor(Protocol):
    def execute(
        self, action: Action, observation: Observation | None = None
    ) -> ExecutionResult: ...


class AuditLogger:
    """Append-only JSONL audit trail for every action and its safety decision."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else None
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, entry: dict[str, Any]) -> None:
        if self.path:
            with self.path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(entry, ensure_ascii=False) + "\n")


class GuardedExecutor:
    """Wraps an executor with safety evaluation, confirmation and audit logging.

    The planner can never bypass this layer: every action goes through
    ``SafetyGate.check`` before touching the real machine.
    """

    def __init__(
        self,
        executor: Executor,
        gate: SafetyGate | None = None,
        audit: AuditLogger | None = None,
    ):
        self.executor = executor
        self.gate = gate or SafetyGate()
        self.audit = audit or AuditLogger()

    def execute(
        self, action: Action, observation: Observation | None = None
    ) -> ExecutionResult:
        decision = self.gate.check(action, observation)
        if not decision.allowed:
            result = ExecutionResult(
                success=False,
                status="denied",
                message=decision.reason,
            )
            self._audit(action, decision, result)
            return result
        try:
            result = self.executor.execute(action, observation)
        except Exception as exc:  # noqa: BLE001
            result = ExecutionResult(
                success=False,
                status="error",
                message=f"{type(exc).__name__}: {exc}",
            )
        self._audit(action, decision, result)
        return result

    def _audit(
        self, action: Action, decision: SafetyDecision, result: ExecutionResult
    ) -> None:
        self.audit.log(
            {
                "ts": time.time(),
                "action": action.to_dict(),
                "safety": {"verdict": decision.verdict, "reason": decision.reason},
                "result": result.to_dict(),
            }
        )


class DryRunExecutor:
    """Simulated machine for demos and tests; never touches the real OS."""

    def __init__(self, machine: Any | None = None):
        self.machine = machine
        self.calls: list[Action] = []

    def execute(
        self, action: Action, observation: Observation | None = None
    ) -> ExecutionResult:
        self.calls.append(action)
        machine = self.machine
        if action.type == ActionType.OPEN_URL:
            url = action.text or action.target.get("url") or ""
            if machine is not None:
                machine.url = url
                machine.last_action = f"open_url({url})"
            return ExecutionResult(True, f"opened {url}", meta={"url": url})
        if action.type == ActionType.READ_SCREEN:
            text = getattr(machine, "page_text", "") if machine is not None else ""
            return ExecutionResult(True, "screen read", meta={"text": text})
        if action.type == ActionType.CLICK:
            if machine is not None:
                machine.last_action = f"click({action.target})"
            return ExecutionResult(
                True, f"clicked {action.target}", meta={"target": action.target}
            )
        if action.type == ActionType.TYPE:
            if machine is not None:
                machine.last_action = f"type({action.text!r})"
            return ExecutionResult(True, f"typed {len(action.text or '')} chars")
        if action.type == ActionType.WAIT:
            return ExecutionResult(True, "waited")
        if action.type == ActionType.DONE:
            return ExecutionResult(True, action.text or "task complete")
        if action.type == ActionType.ABORT:
            return ExecutionResult(False, action.text or "aborted", status="aborted")
        return ExecutionResult(True, f"simulated {action.type.value}")
