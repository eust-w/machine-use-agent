"""Core data structures for Machine Use Agent (MUA)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class ActionType(str, Enum):
    """Unified action space shared by all backends (desktop / web / mobile / robot)."""

    MOVE = "move"
    CLICK = "click"
    DOUBLE_CLICK = "double_click"
    RIGHT_CLICK = "right_click"
    TYPE = "type"
    KEY = "key"
    SCROLL = "scroll"
    WAIT = "wait"
    OPEN_URL = "open_url"
    READ_SCREEN = "read_screen"
    SHELL = "shell"
    DONE = "done"
    ABORT = "abort"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class Action:
    """A single structured action emitted by the planner."""

    type: ActionType
    target: dict[str, Any] = field(default_factory=dict)
    text: str | None = None
    expected: str | None = None
    reason: str | None = None
    risk: RiskLevel | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Action":
        if not isinstance(raw, dict):
            raise ValueError("action must be a JSON object")
        raw_type = raw.get("type", "")
        try:
            action_type = ActionType(str(raw_type).lower())
        except ValueError as exc:
            raise ValueError(f"unknown action type: {raw_type!r}") from exc
        raw_risk = raw.get("risk")
        risk = None
        if raw_risk:
            try:
                risk = RiskLevel(str(raw_risk).lower())
            except ValueError as exc:
                raise ValueError(f"unknown risk level: {raw_risk!r}") from exc
        return cls(
            type=action_type,
            target=dict(raw.get("target") or {}),
            text=raw.get("text"),
            expected=raw.get("expected"),
            reason=raw.get("reason"),
            risk=risk,
            metadata=dict(raw.get("metadata") or {}),
        )

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["type"] = self.type.value
        data["risk"] = self.risk.value if self.risk else None
        return data


@dataclass
class UIElement:
    """A structured element on screen (from AX tree, DOM, or vision grounding)."""

    id: str
    role: str = ""
    label: str = ""
    bounds: list[int] | None = None
    actionable: bool = True


@dataclass
class Observation:
    """What the agent perceives at the start of a step."""

    step: int = 0
    screenshot: str | None = None
    url: str | None = None
    app: str | None = None
    elements: list[UIElement] = field(default_factory=list)
    text: str = ""

    def to_prompt(self, max_elements: int = 80, max_text: int = 4000) -> str:
        lines = [
            f"step={self.step}",
            f"app={self.app or ''}",
            f"url={self.url or ''}",
            f"text={self.text[:max_text]}",
            "elements:",
        ]
        for element in self.elements[:max_elements]:
            lines.append(
                f"  - [{element.id}] role={element.role} "
                f"label={element.label!r} bounds={element.bounds}"
            )
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ExecutionResult:
    """Result of executing (or blocking) one action."""

    success: bool
    message: str = ""
    status: str = "ok"  # ok | denied | blocked | error | timeout | aborted
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StepRecord:
    """One full step: observation -> action -> result."""

    step: int
    action: Action
    result: ExecutionResult
    observation: Observation | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "action": self.action.to_dict(),
            "result": self.result.to_dict(),
            "observation": self.observation.to_dict() if self.observation else None,
        }


@dataclass
class TaskRun:
    """Complete trace of one task run."""

    task: str
    status: str = "max_steps"  # success | aborted | failed | max_steps
    reason: str = ""
    records: list[StepRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task": self.task,
            "status": self.status,
            "reason": self.reason,
            "records": [record.to_dict() for record in self.records],
        }
