"""Tests for gate policy hashing and decision evaluation."""
from models.base import SeverityLevel
from models.gate import GateDecision, GateFinding, GatePolicy
from services.gate.policy import compute_policy_hash, evaluate_policy


def _finding(severity: SeverityLevel, rule_id: str = "rule") -> GateFinding:
    return GateFinding(
        rule_id=rule_id,
        title="Finding",
        description="Description",
        severity=severity,
        source="semgrep",
        file="src/app.py",
        line=1,
    )


class TestPolicyHash:
    def test_is_stable_across_order(self):
        first = GatePolicy(
            fail_on_new=[SeverityLevel.HIGH, SeverityLevel.CRITICAL],
            warn_on_new=[SeverityLevel.LOW, SeverityLevel.MEDIUM, SeverityLevel.INFO],
        )
        second = GatePolicy(
            fail_on_new=[SeverityLevel.CRITICAL, SeverityLevel.HIGH],
            warn_on_new=[SeverityLevel.INFO, SeverityLevel.LOW, SeverityLevel.MEDIUM],
        )
        assert compute_policy_hash(first) == compute_policy_hash(second)

    def test_changes_when_failure_threshold_changes(self):
        first = GatePolicy(fail_on_new=[SeverityLevel.HIGH])
        second = GatePolicy(fail_on_new=[SeverityLevel.CRITICAL])
        assert compute_policy_hash(first) != compute_policy_hash(second)


class TestEvaluatePolicy:
    def test_no_findings_passes(self):
        decision, reason = evaluate_policy([], [], GatePolicy())
        assert decision == GateDecision.PASS
        assert reason == "No new findings in changed files"

    def test_new_critical_fails_with_counts(self):
        decision, reason = evaluate_policy(
            [_finding(SeverityLevel.CRITICAL), _finding(SeverityLevel.HIGH)],
            [],
            GatePolicy(),
        )
        assert decision == GateDecision.FAIL
        assert "1 critical" in reason
        assert "1 high" in reason

    def test_new_medium_warns_but_passes(self):
        decision, reason = evaluate_policy(
            [_finding(SeverityLevel.MEDIUM)], [], GatePolicy()
        )
        assert decision == GateDecision.PASS
        assert "non-blocking" in reason

    def test_scan_error_fails_closed_by_default(self):
        decision, _ = evaluate_policy([], ["semgrep: timeout"], GatePolicy())
        assert decision == GateDecision.ERROR

    def test_scan_error_can_be_allowed(self):
        policy = GatePolicy(fail_on_scan_error=False)
        decision, _ = evaluate_policy([], ["semgrep: timeout"], policy)
        assert decision == GateDecision.PASS

    def test_fail_wins_when_severity_is_in_both_lists(self):
        policy = GatePolicy(
            fail_on_new=[SeverityLevel.HIGH],
            warn_on_new=[SeverityLevel.HIGH],
        )
        decision, _ = evaluate_policy([_finding(SeverityLevel.HIGH)], [], policy)
        assert decision == GateDecision.FAIL

    def test_custom_failure_threshold(self):
        policy = GatePolicy(fail_on_new=[SeverityLevel.MEDIUM])
        decision, _ = evaluate_policy([_finding(SeverityLevel.MEDIUM)], [], policy)
        assert decision == GateDecision.FAIL
