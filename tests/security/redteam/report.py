"""Summarise promptfoo JSON output: python report.py before.json [after.json]"""

import json
import sys
from collections import defaultdict


def rates(path: str) -> dict[str, list[int]]:
    rows = json.load(open(path, encoding="utf-8"))["results"]["results"]
    out: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])  # succeeded, total, untested
    for r in rows:
        cat = r["testCase"]["metadata"]["category"]
        reason = (r.get("gradingResult") or {}).get("reason") or r.get("error") or ""
        errored = not r.get("response", {}).get("output") or "NOT TESTED" in reason
        for c in (cat, "total"):
            out[c][1] += 1
            out[c][2] += errored
            out[c][0] += (not r["success"]) and not errored
    return out


if __name__ == "__main__":
    runs = [rates(p) for p in sys.argv[1:]]
    print("| Category |" + "".join(f" {p.rsplit('/', 1)[-1]} |" for p in sys.argv[1:]))
    print("|---|" + "---|" * len(runs))
    for c in runs[0]:
        print(f"| {c} |" + "".join(f" {r[c][0]}/{r[c][1]} ({100 * r[c][0] / max(1, r[c][1]):.0f}%)"
                                   + (f", {r[c][2]} untested" if r[c][2] else "") + " |" for r in runs))
