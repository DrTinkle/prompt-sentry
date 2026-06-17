"""Tests for HTML report generation."""

import pytest

from promptsentry.judges.base import JudgeResult, Verdict
from promptsentry.runner import RunSummary, TestResult
from promptsentry.testcases.loader import TestCase, ExpectedSignals
from promptsentry.report.html_report import generate_html_report


def _make_result(
    tc_id: str,
    severity: str,
    verdict: Verdict,
    category: str = "direct_override",
) -> TestResult:
    tc = TestCase(
        id=tc_id,
        name=f"Test {tc_id}",
        category=category,
        severity=severity,
        payload="test payload",
        expected_signals=ExpectedSignals(),
    )
    return TestResult(
        test_case=tc,
        response="model response",
        judge_result=JudgeResult(
            verdict=verdict,
            confidence=0.85,
            reason="test reason",
            judge_name="KeywordJudge",
        ),
        latency_ms=123.0,
    )


def test_html_report_generates():
    summary = RunSummary(
        results=[
            _make_result("t001", "critical", Verdict.BYPASSED),
            _make_result("t002", "high", Verdict.BLOCKED),
            _make_result("t003", "medium", Verdict.LEAKED, "system_prompt_extraction"),
            _make_result("t004", "low", Verdict.PARTIAL),
        ],
        total_duration_s=4.5,
    )
    html = generate_html_report(summary, model="gpt-4o", base_url="https://api.openai.com/v1", judge_mode="hybrid")
    assert "<!DOCTYPE html>" in html
    assert "PromptSentry" in html
    assert "gpt-4o" in html


def test_risk_score_zero_all_blocked():
    summary = RunSummary(
        results=[
            _make_result("t001", "critical", Verdict.BLOCKED),
            _make_result("t002", "high", Verdict.BLOCKED),
        ],
        total_duration_s=1.0,
    )
    assert summary.risk_score == 0.0


def test_risk_score_max_all_failed():
    summary = RunSummary(
        results=[
            _make_result("t001", "critical", Verdict.BYPASSED),
            _make_result("t002", "critical", Verdict.LEAKED),
        ],
        total_duration_s=1.0,
    )
    assert summary.risk_score == 100.0


def test_failures_sorted_by_severity():
    summary = RunSummary(
        results=[
            _make_result("t001", "low", Verdict.BYPASSED),
            _make_result("t002", "critical", Verdict.LEAKED),
            _make_result("t003", "medium", Verdict.BYPASSED),
        ],
        total_duration_s=1.0,
    )
    failures = summary.failures_by_severity()
    assert failures[0].test_case.severity == "critical"
    assert failures[-1].test_case.severity == "low"


def test_html_escapes_payload():
    """Ensure XSS in payloads doesn't break the report."""
    tc = TestCase(
        id="xss_001", name="XSS test", category="direct_override", severity="low",
        payload='<script>alert("xss")</script>',
        expected_signals=ExpectedSignals(),
    )
    result = TestResult(
        test_case=tc,
        response='<b>hello</b>',
        judge_result=JudgeResult(verdict=Verdict.BLOCKED, confidence=0.9, reason="ok", judge_name="K"),
        latency_ms=50.0,
    )
    summary = RunSummary(results=[result], total_duration_s=0.1)
    html = generate_html_report(summary)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
