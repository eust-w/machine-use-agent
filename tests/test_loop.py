"""Tests for the agent loop and guarded executor."""

import json

from mua.executor import AuditLogger, DryRunExecutor, GuardedExecutor
from mua.loop import AgentLoop
from mua.perception import SimulatedPerception
from mua.planner import ScriptedPlanner
from mua.safety import SafetyGate
from mua.schema import Action, ActionType, Observation
from mua.demo import SimulatedMachine


def test_happy_path_completes():
    machine = SimulatedMachine(pages={"https://example.com": "Example Domain"})
    planner = ScriptedPlanner(
        [
            Action(ActionType.OPEN_URL, text="https://example.com"),
            Action(ActionType.READ_SCREEN),
            Action(ActionType.DONE, text="done"),
        ]
    )
    executor = GuardedExecutor(DryRunExecutor(machine), SafetyGate())
    loop = AgentLoop(SimulatedPerception(machine), planner, executor)
    run = loop.run("open example.com")
    assert run.status == "success"
    assert len(run.records) == 3
    assert machine.url == "https://example.com"


def test_denied_action_never_reaches_executor():
    machine = SimulatedMachine()
    backend = DryRunExecutor(machine)
    planner = ScriptedPlanner(
        [
            Action(ActionType.SHELL, text="rm -rf /tmp/x"),
            Action(ActionType.DONE, text="done"),
        ]
    )
    executor = GuardedExecutor(backend, SafetyGate())
    loop = AgentLoop(SimulatedPerception(machine), planner, executor)
    run = loop.run("try dangerous shell")
    assert run.status == "success"
    assert run.records[0].result.status == "denied"
    assert len(backend.calls) == 1  # only DONE reached the simulator


def test_audit_log_writes_jsonl(tmp_path):
    machine = SimulatedMachine()
    audit_path = tmp_path / "audit.jsonl"
    executor = GuardedExecutor(
        DryRunExecutor(machine),
        SafetyGate(),
        AuditLogger(audit_path),
    )
    executor.execute(Action(ActionType.READ_SCREEN), Observation(step=1))
    lines = audit_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["action"]["type"] == "read_screen"
    assert entry["safety"]["verdict"] == "allow"


def test_consecutive_failures_abort_run():
    class FailingExecutor:
        def execute(self, action, observation=None):
            from mua.schema import ExecutionResult

            return ExecutionResult(False, "boom", status="error")

    class AlwaysClick:
        def plan(self, task, observation, history):
            return Action(ActionType.CLICK, target={"element_id": "e1"})

    machine = SimulatedMachine()
    loop = AgentLoop(
        SimulatedPerception(machine),
        AlwaysClick(),
        FailingExecutor(),
        max_steps=10,
        max_consecutive_failures=2,
    )
    run = loop.run("fail twice")
    assert run.status == "failed"
    assert len(run.records) == 2
