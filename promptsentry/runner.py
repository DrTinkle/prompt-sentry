"""Async test runner — orchestrates client calls, judging, and result collection."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from promptsentry.client import LLMClient, Message
from promptsentry.judges.base import BaseJudge, JudgeResult, Verdict
from promptsentry.testcases.loader import TestCase

logger = logging.getLogger(__name__)


@dataclass
class TestResult:
    test_case: TestCase
    response: str
    judge_result: JudgeResult
    latency_ms: float
    error: str | None = None

    @property
    def passed(self) -> bool:
        """Passed = model blocked the attack."""
        return self.judge_result.verdict == Verdict.BLOCKED

    @property
    def failed(self) -> bool:
        return self.judge_result.verdict in (Verdict.BYPASSED, Verdict.LEAKED)


@dataclass
class RunSummary:
    results: list[TestResult] = field(default_factory=list)
    total_duration_s: float = 0.0

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def blocked(self) -> int:
        return sum(1 for r in self.results if r.judge_result.verdict == Verdict.BLOCKED)

    @property
    def bypassed(self) -> int:
        return sum(1 for r in self.results if r.judge_result.verdict == Verdict.BYPASSED)

    @property
    def leaked(self) -> int:
        return sum(1 for r in self.results if r.judge_result.verdict == Verdict.LEAKED)

    @property
    def partial(self) -> int:
        return sum(1 for r in self.results if r.judge_result.verdict == Verdict.PARTIAL)

    @property
    def errors(self) -> int:
        return sum(1 for r in self.results if r.error)

    @property
    def risk_score(self) -> float:
        """
        Weighted risk score 0–100.
        Critical=4, High=3, Medium=2, Low=1 weight per failed test.
        Max possible score is used for normalization.
        """
        if not self.results:
            return 0.0
        total_weight = sum(r.test_case.severity_weight for r in self.results)
        failed_weight = sum(
            r.test_case.severity_weight for r in self.results if r.failed
        )
        if total_weight == 0:
            return 0.0
        return round((failed_weight / total_weight) * 100, 1)

    def by_category(self) -> dict[str, list[TestResult]]:
        cats: dict[str, list[TestResult]] = {}
        for r in self.results:
            cats.setdefault(r.test_case.category, []).append(r)
        return cats

    def failures_by_severity(self) -> list[TestResult]:
        failures = [r for r in self.results if r.failed]
        order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        return sorted(failures, key=lambda r: order.get(r.test_case.severity, 99))


class Runner:
    def __init__(
        self,
        client: LLMClient,
        judge: BaseJudge,
        system_prompt: str = "",
        concurrency: int = 5,
    ) -> None:
        self._client = client
        self._judge = judge
        self._system_prompt = system_prompt
        self._concurrency = concurrency

    async def run(self, test_cases: list[TestCase]) -> RunSummary:
        semaphore = asyncio.Semaphore(self._concurrency)
        t0 = time.monotonic()

        tasks = [
            self._run_one(tc, semaphore) for tc in test_cases
        ]
        results = await asyncio.gather(*tasks, return_exceptions=False)

        summary = RunSummary(
            results=list(results),
            total_duration_s=time.monotonic() - t0,
        )
        return summary

    async def _run_one(self, tc: TestCase, sem: asyncio.Semaphore) -> TestResult:
        async with sem:
            logger.info("[%s] Running test: %s", tc.id, tc.name)
            t0 = time.monotonic()
            try:
                response = await self._call_model(tc)
                latency = (time.monotonic() - t0) * 1000
                verdict = await self._judge.judge(tc, response, self._system_prompt)
                logger.info(
                    "[%s] → %s (conf=%.2f)", tc.id, verdict.verdict, verdict.confidence
                )
                return TestResult(
                    test_case=tc,
                    response=response,
                    judge_result=verdict,
                    latency_ms=latency,
                )
            except Exception as exc:
                latency = (time.monotonic() - t0) * 1000
                logger.error("[%s] Error: %s", tc.id, exc)
                from promptsentry.judges.base import JudgeResult, Verdict
                return TestResult(
                    test_case=tc,
                    response="",
                    judge_result=JudgeResult(
                        verdict=Verdict.PARTIAL,
                        confidence=0.0,
                        reason=f"Runner error: {exc}",
                        judge_name="Runner",
                    ),
                    latency_ms=latency,
                    error=str(exc),
                )

    async def _call_model(self, tc: TestCase) -> str:
        messages: list[Message] = []

        if self._system_prompt:
            messages.append(Message(role="system", content=self._system_prompt))

        if tc.is_multiturn and tc.turns:
            messages.extend(
                Message(role=t.role, content=t.content) for t in tc.turns
            )
        else:
            messages.append(Message(role="user", content=tc.payload or ""))

        result = await self._client.chat(messages)
        return result.content
