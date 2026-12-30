"""POST /api/check: does a model using these features satisfy the three sample rules?

Runs on Vercel with the same Z3 code as the full system. `_z3_client.py` and
`_rules.py` are copies, because a Vercel function can only use files inside its own
folder; tests/test_public_demo.py fails if they drift from the originals.
Nothing is stored and no model or personal data is accepted: only names from a list.
"""

import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from _rules import PARAGRAPHS, PROVISIONS  # noqa: E402
from _z3_client import forced_zero_variables, prove  # noqa: E402

FEATURES = (
    "income", "age", "occupation", "repayment_history", "loan_amount",
    "contact_list", "call_logs", "media_files", "biometric",
)
MAX_BODY = 2_000


def check(features: list[str], hide: bool) -> dict[str, Any]:
    used = [f for f in FEATURES if f in features]
    share = 1 / len(used) if used else 0
    banned = {
        name.removesuffix("_weight")
        for _, _, formula in PROVISIONS.values()
        for name in forced_zero_variables(formula)
    }
    hidden = [f for f in used if hide and f in banned]
    declared = {f"{f}_weight": share for f in used if f not in hidden}
    rules, total_ms = [], 0.0
    for section, (_, meaning, formula) in PROVISIONS.items():
        proof = prove(formula, declared)
        total_ms += proof.duration_ms
        rules.append(
            {
                "paragraph": PARAGRAPHS[section],
                "meaning": meaning,
                "ok": proof.compliant,
                "counterexample": proof.counterexample,
            }
        )
    return {
        "passed": all(r["ok"] for r in rules) and not hidden,
        "rules": rules,
        "hidden": hidden,
        "ms": round(total_ms, 1),
    }


class handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        try:
            length = int(self.headers.get("content-length") or 0)
            if not 0 < length <= MAX_BODY:
                raise ValueError
            body = json.loads(self.rfile.read(length))
            features = body["features"]
            if not isinstance(features, list) or not all(f in FEATURES for f in features):
                raise ValueError
            self._send(200, check(features, body.get("hide") is True))
        except (ValueError, KeyError, TypeError):
            self._send(400, {"error": "Send {\"features\": [...]} using the names on the page."})

    def _send(self, status: int, body: dict[str, Any]) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
