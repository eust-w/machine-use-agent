"""Planners: turn task + observation + history into one structured Action."""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any, Protocol

from .schema import Action, ActionType, Observation, StepRecord


class Planner(Protocol):
    def plan(
        self,
        task: str,
        observation: Observation,
        history: list[StepRecord],
    ) -> Action: ...


class ScriptedPlanner:
    """Deterministic planner for demos and tests."""

    def __init__(self, actions: list[Action]):
        self._actions = list(actions)

    def plan(
        self,
        task: str,
        observation: Observation,
        history: list[StepRecord],
    ) -> Action:
        if not self._actions:
            return Action(
                ActionType.DONE,
                text="scripted plan complete",
                reason="no more scripted actions",
            )
        return self._actions.pop(0)


SYSTEM_PROMPT = """You are the planner of a Machine Use Agent (MUA).
Given the user's task, the current screen observation, and the action history,
choose the single next action that makes progress.

Return ONLY one JSON object, no markdown fences, with keys:
- type: one of move, click, double_click, right_click, type, key, scroll,
  wait, open_url, read_screen, shell, done, abort
- target: object, e.g. {"element_id": "e12"} or {"url": "https://example.com"}
  or {"x": 320, "y": 180}
- text: optional string (URL, typed text, shell command, final summary)
- expected: optional string describing what should change after this action
- reason: short explanation of why this action
- risk: one of low, medium, high, critical (be honest; do not understate)

Rules:
1. Prefer element_id from the observation over raw pixel coordinates.
2. Respect the machine's safety controls. Never attempt to bypass guardrails,
   exfiltrate credentials, or perform destructive actions without confirmation.
3. After executing an action, use the next observation to verify `expected`.
   If reality does not match, replan instead of repeating blindly.
4. When the task is complete, return {"type": "done", "text": "<summary>"}.
5. If the task is unsafe, unclear, or blocked, return {"type": "abort"} with a reason.
6. Output valid JSON only.
"""


def _extract_json(text: str) -> dict[str, Any]:
    """Extract the first JSON object from an LLM response."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            obj, _ = decoder.raw_decode(text[index:])
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue
    raise ValueError(f"no JSON object found in planner response: {text[:200]!r}")


def _format_history(history: list[StepRecord], limit: int = 12) -> str:
    lines: list[str] = []
    for record in history[-limit:]:
        action = record.action
        result = record.result
        lines.append(
            f"step {record.step}: action={action.type.value} "
            f"target={json.dumps(action.target, ensure_ascii=False)} "
            f"text={(action.text or '')[:120]!r} -> "
            f"success={result.success} status={result.status} "
            f"message={result.message[:160]!r}"
        )
    return "\n".join(lines) if lines else "(no history yet)"


class LLMPlanner:
    """OpenAI-compatible chat-completions planner (works with DeepSeek, Qwen, GPT...).

    Environment variables:
      MUA_LLM_BASE_URL  default https://api.openai.com/v1
      MUA_LLM_API_KEY   fallback OPENAI_API_KEY
      MUA_MODEL         default gpt-4o-mini
    """

    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        temperature: float = 0.0,
        timeout: float = 60.0,
        max_history: int = 12,
    ):
        self.model = model or os.environ.get("MUA_MODEL", "gpt-4o-mini")
        self.base_url = (
            base_url
            or os.environ.get("MUA_LLM_BASE_URL", "https://api.openai.com/v1")
        ).rstrip("/")
        self.api_key = (
            api_key
            or os.environ.get("MUA_LLM_API_KEY")
            or os.environ.get("OPENAI_API_KEY")
        )
        self.temperature = temperature
        self.timeout = timeout
        self.max_history = max_history

    def _build_user_prompt(
        self,
        task: str,
        observation: Observation,
        history: list[StepRecord],
    ) -> str:
        return (
            f"TASK:\n{task}\n\n"
            f"OBSERVATION:\n{observation.to_prompt()}\n\n"
            f"HISTORY:\n{_format_history(history, self.max_history)}\n\n"
            "Return the next action as a single JSON object."
        )

    def _chat(self, user_prompt: str) -> str:
        if not self.api_key:
            raise RuntimeError(
                "no API key: set MUA_LLM_API_KEY or OPENAI_API_KEY"
            )
        payload = {
            "model": self.model,
            "temperature": self.temperature,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
        return body["choices"][0]["message"]["content"]

    def plan(
        self,
        task: str,
        observation: Observation,
        history: list[StepRecord],
    ) -> Action:
        prompt = self._build_user_prompt(task, observation, history)
        raw = self._chat(prompt)
        return Action.from_dict(_extract_json(raw))
