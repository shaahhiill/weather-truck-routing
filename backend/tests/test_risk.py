"""Risk bands and load rules, checked just below, at and above every limit.

The cases are JSON so the browser's copy of the rules can be tested against them too.
"""

import json
from pathlib import Path

import pytest

from planner.risk import Assessment, Level, assess

CASES = json.loads((Path(__file__).parent / "fixtures" / "risk_cases.json").read_text())


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["why"])
def test_assessment(case):
    result = assess(case["wind"], case["rain"], case["snow"], case["load"])

    assert result == Assessment(
        level=Level[case["level"]] if case["level"] else None,
        causes=tuple(case["causes"]),
        raised_by_load=case["raised_by_load"],
    )


def test_level_labels_are_readable():
    assert [level.label for level in Level] == ["Low", "Moderate", "High", "Severe", "No Travel"]
