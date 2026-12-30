import json
from pathlib import Path

import pytest

from src.lib.model_bundle import SubmissionError, load_submission
from src.lib.xgb_model import ModelFileError, used_features

TREE = {"left_children": [1, -1, -1], "split_indices": [1, 0, 0]}


def model(booster: object, names: object = ("a", "b", "c")) -> bytes:
    return json.dumps(
        {"learner": {"feature_names": names, "gradient_booster": booster}}
    ).encode()


def test_only_features_in_real_splits_count() -> None:
    # index 0 appears only on leaves, where XGBoost stores a meaningless 0
    assert used_features(model({"model": {"trees": [TREE]}})) == {"b"}


def test_dart_models_are_read_too() -> None:
    assert used_features(model({"gbtree": {"model": {"trees": [TREE]}}})) == {"b"}


@pytest.mark.parametrize(
    "content",
    [
        b"not json",
        b"[]",
        model({"model": {"weights": [1]}}),
        model({"model": {"trees": {}}}),
        model({"model": {"trees": [TREE]}}, []),
        model({"model": {"trees": [TREE]}}, ["a"]),
        model({"model": {"trees": [{"left_children": [1], "split_indices": []}]}}),
    ],
)
def test_anything_else_is_refused(content: bytes) -> None:
    with pytest.raises(ModelFileError):
        used_features(content)


def test_a_bundle_with_a_bad_model_file_is_refused(tmp_path: Path) -> None:
    (tmp_path / "m").mkdir()
    (tmp_path / "m" / "profile.json").write_text('{"weights": {"a_weight": 1}}')
    without = load_submission("m", tmp_path)
    assert without.model_features is None
    (tmp_path / "m" / "model.json").write_bytes(model({"model": {"trees": [TREE]}}))
    with_model = load_submission("m", tmp_path)
    assert with_model.model_features == frozenset({"b"})
    assert with_model.bundle_hash != without.bundle_hash
    (tmp_path / "m" / "model.json").write_text("{}")
    with pytest.raises(SubmissionError, match="model.json"):
        load_submission("m", tmp_path)
