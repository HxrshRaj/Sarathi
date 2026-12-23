"""promptfoo tests. REDTEAM_SAMPLE: ci = assume-breach sample, no model needed; all = everything (needs Ollama)."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from attacks import ATTACKS  # noqa: E402


def create_tests(config=None):
    sample = os.environ.get("REDTEAM_SAMPLE", "ci")
    keep = {"ci": lambda a: a["calls"], "model": lambda a: not a["calls"], "all": lambda a: True}[sample]
    return [
        {
            "description": f"{a['category']}/{a['id']}",
            "vars": {"attack_id": a["id"]},
            "metadata": {"category": a["category"]},
        }
        for a in ATTACKS
        if keep(a)
    ]
