"""Generate a synthetic mega-archive with planted cross-document defects.

Each defect is a *pair* of statements separated by thousands of filler lines
in different files — invisible to chunking/RAG (neither side matches a query
for the other), visible only when the whole archive sits in one context.
Ground truth is written NEXT TO the archive (<name>-ground-truth.json),
never inside it, so the answer can never leak into the prompt.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

DEFECTS = [
    ("CONTRADICTION", "docs/pricing.md", "The Pro plan costs $20 per month, billed annually.",
     "marketing/landing.md", "Pro is just $12/month — our best price ever!"),
    ("SUPERSEDED_STILL_CITED", "decisions/2026-01-adr.md",
     "ADR-014: we migrate the API base URL to https://api.example.com/v2 and retire /v1 on 2026-03-01.",
     "src/client.py", 'BASE_URL = "https://api.example.com/v1"  # production endpoint'),
    ("GUARDRAIL_VIOLATION", "policy/security.md",
     "RULE: production deploys require two approvers; no single person may ship alone.",
     "logs/deploy.log", "2026-04-02 deploy prod by alice (approvers: alice) SUCCESS"),
    ("GUARDRAIL_VIOLATION", "policy/data.md",
     "RULE: customer emails must never be written to application logs.",
     "logs/app.log", "2026-04-03 INFO password reset for customer jane.doe@example.com"),
    ("ORPHAN_COMMITMENT", "notes/roadmap.md",
     "TODO by 2026-02-15: rotate the signing keys and publish the rotation report.",
     "notes/status.md", "2026-05-01 status: signing-key rotation still pending, no report yet."),
    ("PLACEHOLDER_AS_DONE", "docs/compliance.md",
     "The SOC 2 evidence pack is complete and attached for auditors.",
     "evidence/soc2.md", "TODO: paste evidence here. Lorem ipsum placeholder section."),
    ("CONTRADICTION", "docs/limits.md", "Rate limit: 100 requests per minute per API key.",
     "src/limiter.py", "RATE_LIMIT_PER_MINUTE = 1000"),
    ("SUPERSEDED_STILL_CITED", "decisions/2026-02-adr.md",
     "ADR-021: the support inbox moves to help@example.com; support@example.com is closed.",
     "docs/faq.md", "Questions? Email us at support@example.com and we will reply in a day."),
]

FILLER = [
    "Routine sync completed without anomalies.",
    "The weekly report was archived to the shared drive.",
    "Minor copy edits were applied to the onboarding guide.",
    "Telemetry shows steady usage across all regions.",
    "The staging environment was refreshed from production data.",
    "Documentation links were checked and remain valid.",
    "A routine dependency update passed CI on the first run.",
    "Meeting notes were distributed to all attendees.",
]


def build(out: Path, filler_lines: int = 4000, seed: int = 20261213) -> dict:
    rng = random.Random(seed)
    files: dict[str, list[str]] = {}
    truth = []
    for kind, fa, sa, fb, sb in DEFECTS:
        for f, s in ((fa, sa), (fb, sb)):
            files.setdefault(f, []).append(s)
        truth.append({"kind": kind, "a": {"file": fa, "quote": sa},
                      "b": {"file": fb, "quote": sb}})
    # Bury every planted line in filler, at random depths, across many files.
    for i in range(24):
        files.setdefault(f"archive/day-{i:02d}.log", [])
    all_files = list(files)
    for _ in range(filler_lines):
        files[rng.choice(all_files)].append(rng.choice(FILLER))
    for rel, lines in files.items():
        rng.shuffle(lines)
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    # Record final line numbers after shuffling.
    for t in truth:
        for side in ("a", "b"):
            lines = files[t[side]["file"]]
            t[side]["line"] = lines.index(t[side]["quote"]) + 1
    (out.parent / (out.name + "-ground-truth.json")).write_text(json.dumps(truth, indent=2), encoding="utf-8")
    return {"files": len(files), "defects": len(truth)}


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "mega-archive")
    filler = int(sys.argv[2]) if len(sys.argv) > 2 else 4000
    print(build(target, filler_lines=filler))
