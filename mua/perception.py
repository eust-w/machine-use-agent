"""Perception adapters: convert screens / DOM / AX trees into Observations."""

from __future__ import annotations

from typing import Any, Protocol

from .schema import Observation, UIElement


class Perception(Protocol):
    def observe(self, step: int = 0) -> Observation: ...


class SimulatedPerception:
    """Reads state from a fake machine object (used in demo/tests)."""

    def __init__(self, machine: Any):
        self.machine = machine

    def observe(self, step: int = 0) -> Observation:
        machine = self.machine
        elements = [
            UIElement(
                id=str(item.get("id", "")),
                role=str(item.get("role", "")),
                label=str(item.get("label", "")),
                bounds=item.get("bounds"),
            )
            for item in getattr(machine, "elements", [])
        ]
        return Observation(
            step=step,
            url=getattr(machine, "url", None),
            app=getattr(machine, "app", None),
            elements=elements,
            text=getattr(machine, "page_text", ""),
        )
