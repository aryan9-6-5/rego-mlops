import time
from collections.abc import Sequence

from src.api.schemas.pipeline import GateName, GateResult, GateStatus, Violation
from src.lib.model_bundle import Submission
from src.lib.regulation_graph import ActiveRule, GraphClient, fetch_active_rules
from src.lib.z3_client import Z3ClientError, prove
from src.pipeline.ci.reporter import (
    explain_hidden_feature,
    explain_rule_violation,
    explain_unused_feature,
    explain_unverifiable,
)

# Not a regulation: marks a profile that does not describe its own model file.
PROFILE_RULE_ID = "MODEL-PROFILE"
PROFILE_ONLY_NOTE = " Only the declared profile was checked: no model file was given."

NO_RULES_MESSAGE = (
    "There are no active regulation rules, so the model cannot be certified."
)


def profile_mismatches(submission: Submission) -> list[Violation]:
    """Where the declared weights disagree with the model file.

    Z3 proves statements about the declared weights, so the proof is only about
    the model if those weights are true to it.
    """
    used = submission.model_features
    if used is None:
        return []
    declared = {
        name.removesuffix("_weight")
        for name, weight in submission.weights.items()
        if weight
    }
    return [
        Violation(rule_id=PROFILE_RULE_ID, plain_english=explain_hidden_feature(f))
        for f in sorted(used - declared)
    ] + [
        Violation(rule_id=PROFILE_RULE_ID, plain_english=explain_unused_feature(f))
        for f in sorted(declared - used)
    ]


def check_rules(rules: Sequence[ActiveRule], submission: Submission) -> GateResult:
    """Z3 check of the model's weights against every active rule.

    Fails closed: no rules, an unparseable rule, an UNKNOWN solver answer, or a
    profile that contradicts the model file all count as a violation.
    """
    started = time.perf_counter()
    rule_ids = [r.rule_id for r in rules]
    violations: list[Violation] = []
    for rule in rules:
        try:
            proof = prove(
                rule.formal_logic,
                submission.weights,
                rule_ids=[rule.rule_id],
                model_version=submission.model_version,
            )
        except Z3ClientError:
            violations.append(Violation(
                rule_id=rule.rule_id, plain_english=explain_unverifiable(rule)
            ))
            continue
        if not proof.compliant:
            counterexample = proof.counterexample or {}
            violations.append(Violation(
                rule_id=rule.rule_id,
                plain_english=(
                    explain_rule_violation(rule, counterexample)
                    if counterexample
                    else explain_unverifiable(rule)
                ),
                counterexample=counterexample,
            ))
    duration_ms = (time.perf_counter() - started) * 1000
    if not rules:
        return GateResult(
            gate=GateName.SYMBOLIC_CHECK,
            status=GateStatus.VIOLATION,
            duration_ms=duration_ms,
            plain_english=NO_RULES_MESSAGE,
        )
    broken = len(violations)
    mismatches = profile_mismatches(submission)
    violations += mismatches
    passed = not violations
    note = PROFILE_ONLY_NOTE if submission.model_features is None else ""
    return GateResult(
        gate=GateName.SYMBOLIC_CHECK,
        status=GateStatus.COMPLIANT if passed else GateStatus.VIOLATION,
        rule_ids=rule_ids,
        duration_ms=duration_ms,
        plain_english=(
            f"The model satisfies all {len(rules)} active rules.{note}"
            if passed
            else f"The model breaks {broken} of {len(rules)} active rules."
            if broken
            else "The model's profile does not match the model file."
        ),
        violations=violations,
    )


def run(graph: GraphClient, submission: Submission) -> GateResult:
    return check_rules(fetch_active_rules(graph), submission)
