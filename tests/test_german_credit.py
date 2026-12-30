"""Real XGBoost models trained on real loans, through the real gates."""

import pytest

from scripts.german_credit import gates


@pytest.mark.parametrize(
    ("name", "statuses"),
    [
        ("uses-everything", ["violation", "compliant", "compliant", "compliant"]),
        ("excludes", ["compliant"] * 4),
        ("false-profile", ["violation", "compliant", "compliant", "compliant"]),
    ],
)
def test_gate_results(name: str, statuses: list[str]) -> None:
    assert [r.status.value for r in gates(name)] == statuses


def test_a_false_profile_is_named_as_such() -> None:
    result = gates("false-profile")[0]
    assert {v.rule_id for v in result.violations} == {"MODEL-PROFILE"}
    assert "foreign worker" in result.violations[0].plain_english
