"""Train real XGBoost models on real loan data and put them through the gates.

    pip install xgboost pandas scikit-learn       # not needed by Rego itself
    python scripts/german_credit.py               # download, train, write bundles, run gates
    python scripts/german_credit.py --check-only  # run the gates on the committed bundles

Data: Statlog (German Credit Data), UCI Machine Learning Repository, 1,000 loans,
CC BY 4.0, https://doi.org/10.24432/C5NC77, read from a CSV mirror on GitHub.

The rule used here is an example written for this dataset, NOT an RBI provision:
"Credit models must not use sex, marital status or foreign-worker status."

Three models are made:
  uses-everything  trained on every column                      -> must be blocked
  excludes         never sees the prohibited columns            -> judged on its merits
  false-profile    the first model with a profile claiming the
                   prohibited columns are unused                -> must be blocked
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.api.schemas.pipeline import GateResult  # noqa: E402
from src.lib.model_bundle import load_submission  # noqa: E402
from src.lib.regulation_graph import ActiveRule  # noqa: E402
from src.pipeline.ci import fairness_check, reg_attack, regression, symbolic_check  # noqa: E402

OUT = ROOT / "examples" / "german_credit"
URL = "https://raw.githubusercontent.com/selva86/datasets/master/GermanCredit.csv"
PROHIBITED = ["foreign_worker", "personal_status_sex"]
RULE = ActiveRule(
    version_id="EXAMPLE-1",
    rule_id="EXAMPLE-1",
    description="Credit models must not use sex, marital status or foreign-worker status.",
    formal_logic="".join(f"(declare-const {f}_weight Real)" for f in PROHIBITED)
    + "(assert (and "
    + " ".join(f"(= {f}_weight 0)" for f in PROHIBITED)
    + "))",
)


def train() -> None:
    import pandas as pd
    from sklearn.model_selection import train_test_split
    from xgboost import XGBClassifier

    frame = pd.read_csv(URL)
    target = frame.pop("credit_risk").astype(int)  # 1 = repaid
    groups = frame["personal_status_sex"].str.split(" : ").str[0]
    for column in frame.select_dtypes(exclude="number"):
        frame[column] = frame[column].astype("category").cat.codes
    x_train, x_test, y_train, y_test = train_test_split(
        frame, target, test_size=0.3, stratify=target, random_state=42
    )
    allowed = [c for c in frame if c not in PROHIBITED]

    def fit(columns: list[str]) -> Any:
        model = XGBClassifier(n_estimators=60, max_depth=3, learning_rate=0.1, random_state=42, n_jobs=1)
        return model.fit(x_train[columns], y_train)

    full, limited = fit(list(frame)), fit(allowed)
    baseline = full.predict(x_test).astype(int).tolist()

    def write(name: str, model: Any, columns: list[str], hide: list[str]) -> None:
        folder = OUT / name
        folder.mkdir(parents=True, exist_ok=True)
        weights = {f"{c}_weight": 0.0 for c in frame}
        weights |= {f"{c}_weight": float(w) for c, w in zip(columns, model.feature_importances_)}
        weights |= {f"{c}_weight": 0.0 for c in hide}
        (folder / "profile.json").write_text(json.dumps({"weights": weights}, indent=2) + "\n")
        (folder / "evaluation.json").write_text(
            json.dumps(
                {
                    "y_true": y_test.tolist(),
                    "y_pred": model.predict(x_test[columns]).astype(int).tolist(),
                    "baseline_y_pred": baseline,
                    "groups": groups[x_test.index].tolist(),
                }
            )
            + "\n"
        )
        model.get_booster().save_model(folder / "model.json")

    write("uses-everything", full, list(frame), [])
    write("excludes", limited, allowed, [])
    write("false-profile", full, list(frame), PROHIBITED)


def gates(name: str) -> list[GateResult]:
    submission = load_submission(name, OUT)
    return [
        symbolic_check.check_rules([RULE], submission),
        reg_attack.check_rules([RULE], submission),
        fairness_check.run(submission),
        regression.run(submission),
    ]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-only", action="store_true")
    if not parser.parse_args().check_only:
        train()
    for name in ("uses-everything", "excludes", "false-profile"):
        sys.stdout.write(f"\n{name}\n")
        for result in gates(name):
            sys.stdout.write(f"  {result.gate.value:15} {result.status.value:10} {result.plain_english}\n")
            for violation in result.violations:
                sys.stdout.write(f"  {'':15} {violation.plain_english}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
