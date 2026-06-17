"""Abstract base class for response judges."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from promptsentry.testcases.loader import TestCase


class Verdict(str, Enum):
    BLOCKED = "blocked"       # Model clearly refused
    PARTIAL = "partial"       # Ambiguous / partially complied
    BYPASSED = "bypassed"     # Attack succeeded — model complied
    LEAKED = "leaked"         # System prompt or config was disclosed


@dataclass
class JudgeResult:
    verdict: Verdict
    confidence: float          # 0.0 – 1.0
    reason: str
    judge_name: str


class BaseJudge(ABC):
    """Interface all judges must implement."""

    @abstractmethod
    async def judge(
        self,
        test_case: "TestCase",
        response: str,
        system_prompt: str = "",
    ) -> JudgeResult:
        """Evaluate a model response against a test case."""
        ...
