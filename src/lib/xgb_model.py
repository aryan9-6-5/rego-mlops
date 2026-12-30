"""Which features does an XGBoost model really use? Read from the model file.

A bundle's `profile.json` is what the training step *says* about the model. This
reads the trees themselves. A tree model's output depends only on the features it
splits on, so a feature that appears in no split provably cannot change any
prediction. The converse is not claimed: a used feature may stand in for a
prohibited one (a proxy), which this check cannot see.

Only the JSON written by `Booster.save_model("model.json")` is read. It is data:
nothing is unpickled or executed.
"""

import json
from typing import Any


class ModelFileError(Exception):
    """Raised when the model file is not an XGBoost JSON model we can read."""


def _trees(booster: dict[str, Any]) -> list[dict[str, Any]]:
    if "gbtree" in booster:  # DART wraps the tree model
        booster = booster["gbtree"]
    trees = booster["model"]["trees"]
    if not isinstance(trees, list):
        raise TypeError("trees")
    return trees


def used_features(content: bytes) -> frozenset[str]:
    """Names of every feature the model splits on."""
    try:
        learner = json.loads(content)["learner"]
        names = learner["feature_names"]
        used: set[int] = set()
        for tree in _trees(learner["gradient_booster"]):
            left, split = tree["left_children"], tree["split_indices"]
            if len(left) != len(split):
                raise ValueError("tree arrays differ in length")
            used.update(int(s) for s, child in zip(split, left) if int(child) != -1)
        if not names and used:
            raise ValueError("no feature names")
        if any(i < 0 or i >= len(names) for i in used):
            raise ValueError("feature index out of range")
        return frozenset(str(names[i]) for i in used)
    except (KeyError, TypeError, ValueError, UnicodeDecodeError, RecursionError) as e:
        raise ModelFileError(
            "model.json is not a readable XGBoost tree model with feature names."
        ) from e
