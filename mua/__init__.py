"""Machine Use Agent (MUA) core package."""

from .loop import AgentLoop
from .schema import (
    Action,
    ActionType,
    ExecutionResult,
    Observation,
    RiskLevel,
    StepRecord,
    TaskRun,
    UIElement,
)

__all__ = [
    "Action",
    "ActionType",
    "AgentLoop",
    "ExecutionResult",
    "Observation",
    "RiskLevel",
    "StepRecord",
    "TaskRun",
    "UIElement",
]
__version__ = "0.1.0"
