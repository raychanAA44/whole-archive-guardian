"""Score a guardian report against planted ground truth (pair recall)."""
from __future__ import annotations

import json
import sys
from pathlib import Path


def score(report: dict, truth: list[dict]) -> dict:
    found = 0
    for t in truth:
        want = {(t["a"]["file"], t["a"]["line"]), (t["b"]["file"], t["b"]["line"])}
        for f in report["findings"]:
            if f.get("kind") != t["kind"]:
                continue
            cited = {(c["file"], int(c["line"])) for c in f.get("citations", [])}
            if want <= cited and len(cited) <= 4:
                found += 1
                break
    return {"planted": len(truth), "found_pairs": found,
            "pair_recall": round(found / len(truth), 3) if truth else None,
            "verified_findings": len(report["findings"]),
            "rejected": len(report.get("rejected", []))}


if __name__ == "__main__":
    report = json.loads(Path(sys.argv[1]).read_text())
    truth = json.loads(Path(sys.argv[2]).read_text())
    print(json.dumps(score(report, truth), indent=2))
