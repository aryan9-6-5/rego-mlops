"""How often does the LLM turn a clause into the right rule?

    OPENROUTER_API_KEY=... poetry run python scripts/benchmark_extraction.py
    ... --runs 3 --model openai/gpt-4o-mini --out docs/EXTRACTION-BENCHMARK.md

Every answer is judged by Z3, not by comparing text: a draft is correct only if it
is logically equivalent to the expected condition. The clauses and labels are in
benchmarks/clauses.py. Costs a few cents of LLM usage per run.
"""

import argparse
import asyncio
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import z3

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from benchmarks.clauses import ALIASES, CLAUSES  # noqa: E402
from src.pipeline.ingestion.extractor import ExtractionError, TextCompleter, extract_rules  # noqa: E402

CORRECT, WRONG, MISSED, INVENTED, UNPARSEABLE, FAILED = (
    "correct", "wrong rule", "missed rule", "invented rule", "unparseable", "call failed",
)
_CANONICAL = {alias: name for name, aliases in ALIASES.items() for alias in aliases}
_WEIGHT = re.compile(r"\b([A-Za-z][A-Za-z0-9_]*)_weight\b")


@dataclass(frozen=True)
class Outcome:
    clause_id: str
    verdict: str


def canonical(formula: str) -> str:
    return _WEIGHT.sub(
        lambda m: f"{_CANONICAL.get(m.group(1).lower(), m.group(1).lower())}_weight", formula
    )


def _declared(condition: str) -> str:
    names = sorted({f"{n}_weight" for n in _WEIGHT.findall(condition)})
    return "".join(f"(declare-const {n} Real)" for n in names) + f"(assert {condition})"


def equivalent(draft: str, expected: str) -> bool:
    """Do both allow exactly the same models? Raises z3.Z3Exception if unparseable.

    Only non-negative weights are compared: feature importances cannot be negative,
    so "not zero" and "greater than zero" mean the same thing here.
    """
    ctx = z3.Context()
    left = z3.And(*z3.parse_smt2_string(canonical(draft), ctx=ctx), z3.BoolVal(True, ctx))
    right = z3.And(*z3.parse_smt2_string(_declared(expected), ctx=ctx))
    solver = z3.Solver(ctx=ctx)
    solver.set("timeout", 5000)
    for name in sorted({f"{n}_weight" for n in _WEIGHT.findall(canonical(draft) + expected)}):
        solver.add(z3.Real(name, ctx) >= 0)
    solver.add(left != right)
    return bool(solver.check() == z3.unsat)


async def judge(llm: TextCompleter, clause_id: str, text: str, expected: str | None) -> Outcome:
    try:
        rules = await extract_rules(llm, text, clause_id)
    except ExtractionError:
        return Outcome(clause_id, CORRECT if expected is None else MISSED)
    except Exception:
        return Outcome(clause_id, FAILED)
    if expected is None:
        return Outcome(clause_id, INVENTED)
    try:
        # one clause may come back as several rules; together they must match
        merged = _merge([r.formal_logic for r in rules])
        return Outcome(clause_id, CORRECT if equivalent(merged, expected) else WRONG)
    except z3.Z3Exception:
        return Outcome(clause_id, UNPARSEABLE)


def _merge(formulas: list[str]) -> str:
    seen: set[str] = set()
    out: list[str] = []
    for formula in formulas:
        text = canonical(formula)
        for declaration in re.findall(r"\(\s*declare-(?:const|fun)\s[^()]*(?:\(\s*\))?[^()]*\)", text):
            text = text.replace(declaration, "", 1)
            if " ".join(declaration.split()) not in seen:
                seen.add(" ".join(declaration.split()))
                out.append(declaration)
        out.append(text)
    return "\n".join(out)


def report(outcomes: list[Outcome], model: str, runs: int) -> str:
    total = Counter(o.verdict for o in outcomes)
    judged = len(outcomes) - total[FAILED]
    lines = [
        "# Rule extraction benchmark",
        "",
        f"Model `{model}`, {runs} run(s), {len(CLAUSES)} clauses. A draft counts as correct only if Z3 "
        "proves it equivalent to the expected condition.",
        "",
        f"**Correct: {total[CORRECT]} of {judged}**" + (f" ({total[FAILED]} calls failed)" if total[FAILED] else ""),
        "",
        "| Outcome | Count |",
        "|---|---|",
        *(f"| {v} | {total[v]} |" for v in (CORRECT, WRONG, MISSED, INVENTED, UNPARSEABLE, FAILED)),
        "",
        "| Clause | Outcomes |",
        "|---|---|",
        *(
            f"| {cid} | {', '.join(o.verdict for o in outcomes if o.clause_id == cid)} |"
            for cid, _, _ in CLAUSES
        ),
        "",
        "The clauses are written in the style of lending rules by the project's author, who also labelled them. "
        "They are short and mostly unambiguous, so real regulations will be harder.",
    ]
    return "\n".join(lines) + "\n"


async def run(llm: TextCompleter, runs: int) -> list[Outcome]:
    return [await judge(llm, *clause) for _ in range(runs) for clause in CLAUSES]


def main() -> int:
    from src.lib.llm_client import LLMClient

    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--model", default="anthropic/claude-3.5-sonnet")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    # no fallback to another model: the score must belong to the model named in the report
    llm = LLMClient(default_model=args.model, fallback_model=args.model)
    text = report(asyncio.run(run(llm, args.runs)), args.model, args.runs)
    sys.stdout.write(text)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
