"""Optional real-machine backends (lazy imports; not required for core/demo).

These are example adapters showing how the abstract MUA loop connects to a
real desktop. Extend with Playwright/ADB/ROS2 adapters for web, mobile, robots.
"""

from __future__ import annotations

import time
from typing import Any

from .schema import Action, ActionType, ExecutionResult, Observation, UIElement


class PyAutoGUIExecutor:
    """Desktop executor using PyAutoGUI. Install with `pip install .[desktop]`."""

    def __init__(self) -> None:
        try:
            import pyautogui  # type: ignore
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise RuntimeError(
                "PyAutoGUIExecutor requires pyautogui: pip install '.[desktop]'"
            ) from exc
        self._pyautogui = pyautogui

    def execute(
        self, action: Action, observation: Observation | None = None
    ) -> ExecutionResult:
        pyautogui = self._pyautogui
        target: dict[str, Any] = action.target
        if action.type == ActionType.MOVE:
            pyautogui.moveTo(target.get("x"), target.get("y"))
        elif action.type == ActionType.CLICK:
            pyautogui.click(target.get("x"), target.get("y"))
        elif action.type == ActionType.DOUBLE_CLICK:
            pyautogui.doubleClick(target.get("x"), target.get("y"))
        elif action.type == ActionType.RIGHT_CLICK:
            pyautogui.rightClick(target.get("x"), target.get("y"))
        elif action.type == ActionType.TYPE:
            pyautogui.write(action.text or "")
        elif action.type == ActionType.KEY:
            pyautogui.press(action.text or "enter")
        elif action.type == ActionType.SCROLL:
            pyautogui.scroll(int(action.text or target.get("amount", 0)))
        elif action.type == ActionType.WAIT:
            time.sleep(float(action.text or 1.0))
        elif action.type in (ActionType.READ_SCREEN, ActionType.OPEN_URL, ActionType.SHELL):
            return ExecutionResult(
                False,
                f"{action.type.value} is not supported by PyAutoGUIExecutor",
                status="error",
            )
        else:
            return ExecutionResult(True, "no-op")
        return ExecutionResult(True, f"{action.type.value} done")


class DesktopPerception:
    """Minimal desktop perception: screenshot + optional element list.

    A production implementation should merge OS accessibility trees (macOS AX /
    Windows UIA / AT-SPI) with a vision model to ground elements.
    """

    def __init__(self, screenshot_dir: str = "/tmp/mua-screenshots") -> None:
        try:
            import pyautogui  # type: ignore
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise RuntimeError(
                "DesktopPerception requires pyautogui: pip install '.[desktop]'"
            ) from exc
        self._pyautogui = pyautogui
        self.screenshot_dir = screenshot_dir

    def observe(self, step: int = 0) -> Observation:
        import os

        os.makedirs(self.screenshot_dir, exist_ok=True)
        path = os.path.join(self.screenshot_dir, f"step-{step}.png")
        self._pyautogui.screenshot(path)
        return Observation(step=step, screenshot=path, elements=[], text="")
