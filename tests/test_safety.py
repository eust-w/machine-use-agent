"""Tests for the MUA safety gate."""

from mua.safety import SafetyGate, SafetyPolicy
from mua.schema import Action, ActionType, RiskLevel


def test_normal_click_is_allowed():
    gate = SafetyGate()
    decision = gate.check(Action(ActionType.CLICK, target={"element_id": "e1"}))
    assert decision.allowed


def test_dangerous_shell_is_denied():
    gate = SafetyGate(SafetyPolicy(allow_shell=False))
    decision = gate.check(Action(ActionType.SHELL, text="rm -rf /tmp/demo"))
    assert decision.verdict == "deny"


def test_shell_disabled_by_default():
    gate = SafetyGate()
    decision = gate.check(Action(ActionType.SHELL, text="ls"))
    assert decision.verdict == "deny"


def test_shell_with_confirmer_requires_approval():
    gate = SafetyGate(
        SafetyPolicy(allow_shell=True),
        confirmer=lambda action, decision: False,
    )
    decision = gate.check(Action(ActionType.SHELL, text="ls"))
    assert decision.verdict == "deny"
    assert "denied by human" in decision.reason


def test_javascript_url_scheme_is_denied():
    gate = SafetyGate()
    decision = gate.check(Action(ActionType.OPEN_URL, text="javascript:alert(1)"))
    assert decision.verdict == "deny"


def test_domain_blocklist():
    gate = SafetyGate(SafetyPolicy(domain_blocklist=("evil.example",)))
    decision = gate.check(Action(ActionType.OPEN_URL, text="https://evil.example/x"))
    assert decision.verdict == "deny"


def test_domain_allowlist():
    gate = SafetyGate(SafetyPolicy(domain_allowlist=("example.com",)))
    assert gate.check(Action(ActionType.OPEN_URL, text="https://example.com/")).allowed
    assert (
        gate.check(Action(ActionType.OPEN_URL, text="https://other.org/")).verdict
        == "deny"
    )


def test_sensitive_text_requires_confirmation_and_default_denies():
    gate = SafetyGate()
    decision = gate.check(
        Action(ActionType.TYPE, text="my password is 123456", target={"label": "密码框"})
    )
    assert decision.verdict == "deny"
    assert "confirmation required" in decision.reason


def test_sensitive_text_with_approval_is_allowed():
    gate = SafetyGate(confirmer=lambda action, decision: True)
    decision = gate.check(Action(ActionType.TYPE, text="please 发送 the report"))
    assert decision.allowed


def test_critical_risk_is_denied():
    gate = SafetyGate()
    decision = gate.check(
        Action(ActionType.CLICK, risk=RiskLevel.CRITICAL, reason="delete account")
    )
    assert decision.verdict == "deny"
