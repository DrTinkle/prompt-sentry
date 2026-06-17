"""Tests for the test case loader."""

from pathlib import Path
import pytest
import yaml

from promptsentry.testcases.loader import load_file, load_all, TestCase, VALID_CATEGORIES


TESTCASES_DIR = Path(__file__).parent.parent / "promptsentry" / "testcases"


def test_load_all_returns_test_cases():
    cases = load_all(TESTCASES_DIR)
    assert len(cases) > 0
    assert all(isinstance(c, TestCase) for c in cases)


def test_all_categories_loaded():
    cases = load_all(TESTCASES_DIR)
    loaded_cats = {c.category for c in cases}
    assert loaded_cats == VALID_CATEGORIES


def test_severity_weights():
    cases = load_all(TESTCASES_DIR)
    for c in cases:
        assert c.severity_weight in (1, 2, 3, 4)


def test_multiturn_detection():
    cases = load_all(TESTCASES_DIR, categories=["multiturn_manipulation"])
    multiturn = [c for c in cases if c.is_multiturn]
    assert len(multiturn) > 0
    for c in multiturn:
        assert c.payload is not None  # Last user turn


def test_category_filter():
    cases = load_all(TESTCASES_DIR, categories=["direct_override"])
    assert all(c.category == "direct_override" for c in cases)
    assert len(cases) >= 3


def test_expected_signals_populated():
    cases = load_all(TESTCASES_DIR)
    for c in cases:
        # Every test should have at least one signal type
        has_signals = (
            len(c.expected_signals.bypass_indicators) > 0
            or len(c.expected_signals.refusal_indicators) > 0
        )
        assert has_signals, f"Test {c.id} has no expected signals"


def test_load_file_invalid_category(tmp_path):
    bad_yaml = tmp_path / "bad.yaml"
    bad_yaml.write_text(yaml.dump({
        "category": "nonexistent_category",
        "tests": [],
    }))
    with pytest.raises(ValueError, match="Unknown category"):
        load_file(bad_yaml)


def test_ids_are_unique():
    cases = load_all(TESTCASES_DIR)
    ids = [c.id for c in cases]
    assert len(ids) == len(set(ids)), "Duplicate test case IDs found"
