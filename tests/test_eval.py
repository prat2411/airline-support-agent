"""Checks the eval cases and scoring rules without calling the API."""

from eval.run_eval import has_fact, load_cases
from tools import TOOL_REGISTRY


def test_cases_are_valid():
    cases = load_cases()
    assert len({case["id"] for case in cases}) == len(cases) == 25
    for case in cases:
        assert case["turns"] and case["expected_fact"]
        assert set(case["expected_tools"]) <= set(TOOL_REGISTRY)


def test_has_fact_ignores_formatting():
    assert has_fact("The fare is $1,200.", "1200")
    assert has_fact("Flight is ON\u202fTIME", "on time")
    assert has_fact("Reference: BK\u20111A2B3C", "BK-")
    assert not has_fact("The fare is $650.", "1200")
