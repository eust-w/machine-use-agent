"""Risk policy and human confirmation gate for MUA actions."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.parse import urlparse

from .schema import Action, ActionType, Observation, RiskLevel

ConfirmationHandler = Callable[[Action, "SafetyDecision"], bool]

DEFAULT_SENSITIVE_KEYWORDS = (
    "password",
    "passwd",
    "secret",
    "api key",
    "token",
    "credit card",
    "支付",
    "付款",
    "转账",
    "删除",
    "格式化",
    "密码",
    "验证码",
    "发布",
    "发送",
    "提交订单",
)

DEFAULT_DENIED_SHELL_PATTERNS = (
    r"\brm\s+-[a-zA-Z]*[rf]",
    r"\bdd\s+",
    r"\bmkfs\b",
    r"\bshutdown\b",
    r"\breboot\b",
    r"\bkillall\b",
    r":\(\)\s*\{",
    r"\bchmod\s+777\b",
    r"\bcurl\b.*\|\s*(sh|bash)",
    r"\bwget\b.*\|\s*(sh|bash)",
)


@dataclass
class SafetyPolicy:
    """Configurable guardrails. Conservative by default."""

    allow_shell: bool = False
    require_confirmation_for: set[ActionType] = field(
        default_factory=lambda: {ActionType.SHELL}
    )
    sensitive_keywords: tuple[str, ...] = DEFAULT_SENSITIVE_KEYWORDS
    denied_shell_patterns: tuple[str, ...] = DEFAULT_DENIED_SHELL_PATTERNS
    allowed_url_schemes: tuple[str, ...] = ("http", "https")
    domain_allowlist: tuple[str, ...] = ()
    domain_blocklist: tuple[str, ...] = ()
    deny_critical_risk: bool = True
    require_confirmation_for_high_risk: bool = True


@dataclass
class SafetyDecision:
    verdict: str  # allow | confirm | deny
    reason: str = ""

    @property
    def allowed(self) -> bool:
        return self.verdict == "allow"


class SafetyGate:
    """Evaluates every action before it reaches the machine."""

    def __init__(
        self,
        policy: SafetyPolicy | None = None,
        confirmer: ConfirmationHandler | None = None,
    ):
        self.policy = policy or SafetyPolicy()
        self.confirmer = confirmer

    def evaluate(
        self,
        action: Action,
        observation: Observation | None = None,
        context: dict[str, Any] | None = None,
    ) -> SafetyDecision:
        policy = self.policy

        # 1. Shell commands: disabled by default, critical patterns always denied.
        if action.type == ActionType.SHELL:
            cmd = (action.text or action.target.get("command") or "").strip()
            for pattern in policy.denied_shell_patterns:
                if re.search(pattern, cmd, flags=re.IGNORECASE):
                    return SafetyDecision(
                        "deny", f"shell command matches denied pattern: {pattern}"
                    )
            if not policy.allow_shell:
                return SafetyDecision("deny", "shell execution is disabled by policy")
            return SafetyDecision("confirm", "shell command requires explicit confirmation")

        # 2. URLs: scheme + optional domain allow/block lists.
        if action.type == ActionType.OPEN_URL:
            url = (action.text or action.target.get("url") or "").strip()
            parsed = urlparse(url)
            if parsed.scheme.lower() not in policy.allowed_url_schemes:
                return SafetyDecision(
                    "deny", f"url scheme not allowed: {parsed.scheme or '(empty)'}"
                )
            host = (parsed.hostname or "").lower()
            blocklist = tuple(d.lower() for d in policy.domain_blocklist)
            if blocklist and any(
                host == d or host.endswith("." + d) for d in blocklist
            ):
                return SafetyDecision("deny", f"domain blocked: {host}")
            if policy.domain_allowlist:
                allowlist = tuple(d.lower() for d in policy.domain_allowlist)
                if not any(host == d or host.endswith("." + d) for d in allowlist):
                    return SafetyDecision(
                        "deny", f"domain not in allowlist: {host}"
                    )

        # 3. Explicit risk annotations from the planner (never trusted as a bypass).
        if action.risk in (RiskLevel.HIGH, RiskLevel.CRITICAL):
            if action.risk == RiskLevel.CRITICAL and policy.deny_critical_risk:
                return SafetyDecision(
                    "deny",
                    f"critical risk action denied: {action.reason or action.type.value}",
                )
            if policy.require_confirmation_for_high_risk:
                return SafetyDecision(
                    "confirm", f"{action.risk.value} risk action requires confirmation"
                )

        # 4. Sensitive content keywords (typing passwords, payments, publishing...).
        haystack = " ".join(
            filter(
                None,
                [
                    action.text or "",
                    str(action.target.get("label", "")),
                    action.reason or "",
                ],
            )
        ).lower()
        for keyword in policy.sensitive_keywords:
            if keyword.lower() in haystack:
                return SafetyDecision(
                    "confirm", f"sensitive keyword detected: {keyword}"
                )

        # 5. Action types configured to always require confirmation.
        if action.type in policy.require_confirmation_for:
            return SafetyDecision(
                "confirm", f"{action.type.value} requires confirmation"
            )

        return SafetyDecision("allow", "allowed by policy")

    def check(
        self,
        action: Action,
        observation: Observation | None = None,
        context: dict[str, Any] | None = None,
    ) -> SafetyDecision:
        decision = self.evaluate(action, observation, context)
        if decision.verdict != "confirm":
            return decision
        if self.confirmer is None:
            return SafetyDecision(
                "deny",
                f"confirmation required but no confirmer configured ({decision.reason})",
            )
        approved = bool(self.confirmer(action, decision))
        if approved:
            return SafetyDecision("allow", f"confirmed by human ({decision.reason})")
        return SafetyDecision("deny", f"denied by human ({decision.reason})")
