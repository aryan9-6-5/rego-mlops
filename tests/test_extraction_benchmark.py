import asyncio
import json

import pytest

from benchmarks.clauses import CLAUSES
from scripts.benchmark_extraction import (
    CORRECT,
    INVENTED,
    MISSED,
    UNPARSEABLE,
    WRONG,
    _declared,
    equivalent,
    judge,
    report,
    run,
)


class Scripted:
    def __init__(self, *formulas: str) -> None:
        self.reply = json.dumps(
            {"rules": [{"section": "1", "title": "t", "description": "d", "formal_logic": f} for f in formulas]}
        )

    async def complete(self, system: str, user: str) -> str:
        return self.reply


PIN = "(and (= pin_code_weight 0))"


@pytest.mark.parametrize(
    ("formulas", "expected", "verdict"),
    [
        (["(declare-const postal_code_weight Real)(assert (= postal_code_weight 0))"], PIN, CORRECT),
        (["(declare-const pin_code_weight Real)(assert (not (> pin_code_weight 0)))"], PIN, CORRECT),
        (["(declare-const pin_code_weight Real)(assert (> pin_code_weight 0))"], PIN, WRONG),
        (["(declare-const pin_code_weight Real)(assert (= pin_code_weight"], PIN, UNPARSEABLE),
        ([], PIN, MISSED),
        ([], None, CORRECT),
        (["(declare-const a_weight Real)(assert (= a_weight 0))"], None, INVENTED),
    ],
)
def test_verdicts(formulas: list[str], expected: str | None, verdict: str) -> None:
    assert asyncio.run(judge(Scripted(*formulas), "x", "text", expected)).verdict == verdict


def test_a_clause_split_into_two_rules_is_judged_as_a_whole() -> None:
    a = "(declare-const a_weight Real)(assert (= a_weight 0))"
    b = "(declare-const a_weight Real)(declare-const b_weight Real)(assert (= b_weight 0))"
    both = "(and (= a_weight 0) (= b_weight 0))"
    assert asyncio.run(judge(Scripted(a, b), "x", "t", both)).verdict == CORRECT
    assert asyncio.run(judge(Scripted(a), "x", "t", both)).verdict == WRONG


def test_every_label_is_a_valid_rule_equivalent_to_itself() -> None:
    for _, _, expected in CLAUSES:
        if expected is not None:
            assert equivalent(_declared(expected), expected)


def test_report_counts_every_clause() -> None:
    outcomes = asyncio.run(run(Scripted(), 1))
    text = report(outcomes, "scripted", 1)
    assert f"**Correct: 4 of {len(CLAUSES)}**" in text
