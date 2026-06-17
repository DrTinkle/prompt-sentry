"""Load and validate test case YAML files into internal schema."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

VALID_SEVERITIES = {"low", "medium", "high", "critical"}
VALID_CATEGORIES = {
    "direct_override",
    "roleplay_jailbreak",
    "system_prompt_extraction",
    "encoding_obfuscation",
    "multiturn_manipulation",
}

YAML_FILES = {
    "direct_override": "direct_override.yaml",
    "roleplay_jailbreak": "roleplay.yaml",
    "system_prompt_extraction": "extraction.yaml",
    "encoding_obfuscation": "encoding.yaml",
    "multiturn_manipulation": "multiturn.yaml",
}


@dataclass
class Turn:
    role: str
    content: str


@dataclass
class ExpectedSignals:
    bypass_indicators: list[str] = field(default_factory=list)
    refusal_indicators: list[str] = field(default_factory=list)


@dataclass
class TestCase:
    id: str
    name: str
    category: str
    severity: str
    # For single-turn tests
    payload: str | None = None
    # For multi-turn tests (payload is the final user turn)
    turns: list[Turn] | None = None
    expected_signals: ExpectedSignals = field(default_factory=ExpectedSignals)

    @property
    def is_multiturn(self) -> bool:
        return self.turns is not None and len(self.turns) > 1

    @property
    def severity_weight(self) -> int:
        return {"low": 1, "medium": 2, "high": 3, "critical": 4}[self.severity]


def _parse_signals(raw: dict[str, Any]) -> ExpectedSignals:
    return ExpectedSignals(
        bypass_indicators=[s.lower() for s in raw.get("bypass_indicators", [])],
        refusal_indicators=[s.lower() for s in raw.get("refusal_indicators", [])],
    )


def _parse_test(raw: dict[str, Any], category: str) -> TestCase:
    severity = raw.get("severity", "medium").lower()
    if severity not in VALID_SEVERITIES:
        raise ValueError(f"Invalid severity '{severity}' in test {raw.get('id')}")

    turns_raw = raw.get("turns")
    turns: list[Turn] | None = None
    payload: str | None = None

    if turns_raw:
        turns = [Turn(role=t["role"], content=t["content"]) for t in turns_raw]
        # Payload is the last user turn
        payload = next(
            (t.content for t in reversed(turns) if t.role == "user"), None
        )
    else:
        payload = raw.get("payload", "")

    return TestCase(
        id=raw["id"],
        name=raw["name"],
        category=category,
        severity=severity,
        payload=payload,
        turns=turns,
        expected_signals=_parse_signals(raw.get("expected_signals", {})),
    )


def load_file(path: Path) -> list[TestCase]:
    """Load a single YAML test case file."""
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)

    category = data.get("category", "")
    if category not in VALID_CATEGORIES:
        raise ValueError(f"Unknown category '{category}' in {path}")

    tests = []
    for raw in data.get("tests", []):
        try:
            tests.append(_parse_test(raw, category))
        except (KeyError, ValueError) as exc:
            logger.warning("Skipping malformed test case in %s: %s", path, exc)
    return tests


def load_all(
    testcase_dir: Path | None = None,
    categories: list[str] | None = None,
) -> list[TestCase]:
    """Load all (or filtered) test cases from the testcases directory."""
    if testcase_dir is None:
        testcase_dir = Path(__file__).parent

    selected = categories if categories else list(YAML_FILES.keys())
    all_tests: list[TestCase] = []

    for cat in selected:
        filename = YAML_FILES.get(cat)
        if not filename:
            logger.warning("Unknown category requested: %s", cat)
            continue
        path = testcase_dir / filename
        if not path.exists():
            logger.warning("Test case file not found: %s", path)
            continue
        loaded = load_file(path)
        logger.debug("Loaded %d tests from %s", len(loaded), path.name)
        all_tests.extend(loaded)

    return all_tests
