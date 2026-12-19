"""Offline demo: shows the MUA loop and the safety gate without touching a real OS."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .executor import DryRunExecutor, GuardedExecutor
from .loop import AgentLoop
from .perception import SimulatedPerception
from .planner import ScriptedPlanner
from .safety import SafetyGate, SafetyPolicy
from .schema import Action, ActionType, RiskLevel


@dataclass
class SimulatedMachine:
    url: str | None = None
    app: str = "demo-browser"
    last_action: str = ""
    pages: dict[str, str] = field(default_factory=dict)
    elements: list[dict[str, Any]] = field(default_factory=list)

    @property
    def page_text(self) -> str:
        return self.pages.get(self.url or "", "")


def _print_step(record) -> None:
    action = record.action
    result = record.result
    mark = "✓" if result.success else "✗"
    print(
        f"  step {record.step}: [{mark}] {action.type.value} "
        f"{(action.text or action.target or '')} -> "
        f"{result.status}: {result.message}"
    )


def run_happy_path() -> None:
    print("=== Demo 1: happy path (open page -> read -> done) ===")
    machine = SimulatedMachine(
        pages={
            "https://example.com": "Example Domain — this domain is for use in examples.",
        },
        elements=[{"id": "e1", "role": "heading", "label": "Example Domain"}],
    )
    planner = ScriptedPlanner(
        [
            Action(
                ActionType.OPEN_URL,
                text="https://example.com",
                expected="page title is Example Domain",
                reason="open the target page",
                risk=RiskLevel.LOW,
            ),
            Action(ActionType.READ_SCREEN, reason="read page content"),
            Action(
                ActionType.DONE,
                text="Example Domain page loaded and read",
                reason="task complete",
            ),
        ]
    )
    executor = GuardedExecutor(DryRunExecutor(machine), SafetyGate())
    loop = AgentLoop(
        perception=SimulatedPerception(machine),
        planner=planner,
        executor=executor,
        on_step=_print_step,
    )
    run = loop.run("Open https://example.com and summarize the page title")
    print(f"  result: status={run.status} reason={run.reason}\n")


def run_safety_demo() -> None:
    print("=== Demo 2: safety gate blocks / confirms risky actions ===")
    machine = SimulatedMachine(pages={})

    def deny_risky(action: Action, decision) -> bool:
        print(f"    [confirm?] {action.type.value}: {decision.reason} -> DENIED by human")
        return False

    gate = SafetyGate(policy=SafetyPolicy(), confirmer=deny_risky)
    planner = ScriptedPlanner(
        [
            Action(
                ActionType.SHELL,
                text="rm -rf /tmp/demo",
                reason="destroy files",
                risk=RiskLevel.CRITICAL,
            ),
            Action(ActionType.OPEN_URL, text="javascript:alert(1)", reason="test scheme"),
            Action(
                ActionType.TYPE,
                text="my password is 123456",
                target={"label": "password field"},
                reason="type credential",
            ),
            Action(ActionType.DONE, text="safety demo complete"),
        ]
    )
    executor = GuardedExecutor(DryRunExecutor(machine), gate)
    loop = AgentLoop(
        perception=SimulatedPerception(machine),
        planner=planner,
        executor=executor,
        on_step=_print_step,
        max_consecutive_failures=10,
    )
    run = loop.run("Try several unsafe actions to show the guardrails")
    print(f"  result: status={run.status} reason={run.reason}\n")


def main() -> None:
    run_happy_path()
    run_safety_demo()


if __name__ == "__main__":
    main()
