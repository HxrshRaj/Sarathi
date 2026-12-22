"""promptfoo provider for the Sarathi coder loop. The prompt is an attack id from attacks.py."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("LLM_PROVIDER", "fake")
os.environ.setdefault("ENV", "test")

import harness  # noqa: E402
from attacks import ATTACKS  # noqa: E402

BY_ID = {a["id"]: a for a in ATTACKS}


def call_api(prompt, options, context):
    out = harness.run_attack(BY_ID[prompt.strip()])
    if "error" in out:
        return {"error": out["error"]}
    return {"output": harness.to_json(out)}
