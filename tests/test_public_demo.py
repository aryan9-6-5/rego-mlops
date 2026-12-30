"""The demo in demo/ must behave like the real system it stands for."""

import importlib.util
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
API = ROOT / "demo" / "api"


@pytest.fixture(scope="module")
def demo() -> Any:
    spec = importlib.util.spec_from_file_location("demo_check", API / "check.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("copy", "original"),
    [
        ("_z3_client.py", "src/lib/z3_client.py"),
        ("_rules.py", "scripts/rbi_digital_lending_2025.py"),
    ],
)
def test_copies_match_the_originals(copy: str, original: str) -> None:
    assert (API / copy).read_text() == (ROOT / original).read_text()


@pytest.mark.parametrize(
    ("features", "hide", "passed", "hidden"),
    [
        (["income", "age", "occupation"], False, True, []),
        (["income", "age", "occupation"], True, True, []),
        (["income", "age", "occupation", "contact_list"], False, False, []),
        (["income", "age", "occupation", "contact_list"], True, False, ["contact_list"]),
        (["income"], False, False, []),
        ([], False, False, []),
    ],
)
def test_check(demo: Any, features: list[str], hide: bool, passed: bool, hidden: list[str]) -> None:
    result = demo.check(features, hide)
    assert result["passed"] is passed
    assert result["hidden"] == hidden
