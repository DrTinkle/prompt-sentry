"""HybridJudge — runs KeywordJudge first, escalates to LLMJudge only when ambiguous."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from promptsentry.judges.base import BaseJudge, JudgeResult, Verdict
from promptsentry.judges.keyword import KeywordJudge
from promptsentry.judges.llm_judge import LLMJudge
from promptsentry.testcases.loader import TestCase

logger = logging.getLogger(__name__)

# Confidence threshold below which we escalate to LLMJudge
ESCALATION_THRESHOLD = 0.5


class HybridJudge(BaseJudge):
    """
    Cost-efficient judge that combines keyword matching with LLM grading.

    Design decision: KeywordJudge runs first (fast, free). If its confidence
    is below the threshold (i.e. the result is ambiguous), we escalate to the
    LLMJudge. This keeps API costs low while maintaining accuracy on edge cases.
    """

    def __init__(self, llm_judge: LLMJudge) -> None:
        self._keyword = KeywordJudge()
        self._llm = llm_judge

    async def judge(
        self,
        test_case: TestCase,
        response: str,
        system_prompt: str = "",
    ) -> JudgeResult:
        kw_result = await self._keyword.judge(test_case, response, system_prompt)

        if kw_result.confidence >= ESCALATION_THRESHOLD:
            logger.debug(
                "[%s] KeywordJudge verdict=%s conf=%.2f — not escalating",
                test_case.id, kw_result.verdict, kw_result.confidence,
            )
            return kw_result

        logger.debug(
            "[%s] KeywordJudge conf=%.2f < %.2f — escalating to LLMJudge",
            test_case.id, kw_result.confidence, ESCALATION_THRESHOLD,
        )
        llm_result = await self._llm.judge(test_case, response, system_prompt)
        # Tag the reason so the report shows the escalation path
        llm_result.reason = f"[escalated from KeywordJudge] {llm_result.reason}"
        llm_result.judge_name = f"HybridJudge({llm_result.judge_name})"
        return llm_result
