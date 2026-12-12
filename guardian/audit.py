"""The audit itself: ONE Savant request over the whole packed archive.

Why one request matters: the findings we hunt are *relational* — a decision
recorded in January contradicted by a config changed in March, a guardrail
stated in a policy doc violated in a log three directories away. Retrieval
returns the passages that look like the query; it cannot return the passage
that contradicts another passage, because neither one is the query. Holding
the entire archive in a single 4M-token context is the only way the model can
compare every statement against every other statement.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

from .pack import PackedArchive

API_BASE = "https://api.subq.ai/v1"  # locked: Savant does the core work
MODEL = "subq-savant-1.4"

INSTRUCTIONS = """\
You are Whole-Archive Guardian, an auditor reading an ENTIRE archive in one
context: source code, docs, decision records, logs and chat exports, each file
inlined between @@FILE path@@ markers with numbered lines (format: N|text).

Find problems that only appear when the whole archive is read together:
1. CONTRADICTION — two places state incompatible facts, values or decisions.
2. SUPERSEDED_STILL_CITED — an old decision/value that was replaced, but a
   later document or config still uses the old one.
3. GUARDRAIL_VIOLATION — a stated rule/policy in the archive is violated by
   code, config or a log entry elsewhere in the archive.
4. ORPHAN_COMMITMENT — a TODO/promise/deadline with no later evidence it was
   done, or whose deadline has passed inside the archive's own timeline.
5. PLACEHOLDER_AS_DONE — placeholder/stub/mock content presented as finished.

Rules:
- Every finding MUST cite BOTH sides (except ORPHAN_COMMITMENT: cite the
  commitment and the latest related mention). Citation = {"file": path,
  "line": number, "quote": exact text of that line, copied verbatim}.
- Never invent a line. If you cannot quote it exactly, do not report it.
- Prefer few, certain, high-impact findings over many speculative ones.
- Ignore style, typos and anything a linter would catch.

Reply with ONLY a JSON object:
{"archive_summary": "2-3 sentences: what this archive is",
 "findings": [{"kind": "CONTRADICTION|SUPERSEDED_STILL_CITED|GUARDRAIL_VIOLATION|ORPHAN_COMMITMENT|PLACEHOLDER_AS_DONE",
   "severity": "BLOCK|WARN",
   "title": "short title",
   "explanation": "why these two places cannot both be right / what breaks",
   "citations": [{"file": "...", "line": 1, "quote": "..."}, {"file": "...", "line": 2, "quote": "..."}],
   "next_action": "one deterministic fix"}]}
"""


def build_prompt(packed: PackedArchive) -> str:
    return (INSTRUCTIONS
            + f"\nArchive: {len(packed.files)} files, {packed.chars:,} chars, "
              f"~{packed.est_tokens:,} estimated tokens, inlined in full below.\n"
            + packed.text)


def call_savant(prompt: str, api_key: str | None = None, timeout: int = 900) -> dict:
    """Single OpenAI-compatible chat-completions request to SubQ Savant."""
    key = api_key or os.environ.get("SUBQ_API_KEY")
    if not key:
        raise RuntimeError(
            "SUBQ_API_KEY is not set. Get a free key at https://console.subq.ai "
            "(Savant is free through Dec 13, 2026), then: export SUBQ_API_KEY=...")
    body = json.dumps({
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        # Savant reasons before answering and only accepts temperature 1.
        "temperature": 1,
    }).encode()
    req = urllib.request.Request(
        API_BASE.rstrip("/") + "/chat/completions", data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"SubQ API HTTP {e.code}: {e.read().decode(errors='replace')[:500]}") from e
    Path("guardian-raw-response.json").write_text(json.dumps(payload), encoding="utf-8")
    choices = payload.get("choices") or []
    if not choices:
        raise RuntimeError(f"SubQ API returned no choices: {str(payload)[:500]}")
    text = choices[0].get("message", {}).get("content") or ""
    return {"raw": text, "usage": payload.get("usage", {}), "model": payload.get("model", MODEL)}


def parse_findings(raw: str) -> dict:
    """Extract the JSON object, tolerating code fences / surrounding prose."""
    raw = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", raw, re.S)
    candidate = fence.group(1) if fence else raw[raw.find("{"): raw.rfind("}") + 1]
    data = json.loads(candidate)
    if not isinstance(data.get("findings"), list):
        raise ValueError("model reply has no findings list")
    return data


KINDS = {"CONTRADICTION", "SUPERSEDED_STILL_CITED", "GUARDRAIL_VIOLATION",
         "ORPHAN_COMMITMENT", "PLACEHOLDER_AS_DONE"}


def verify_citations(data: dict, packed: PackedArchive) -> dict:
    """Anti-hallucination gate: every quote must exist at its cited file:line.

    Model output is untrusted input: malformed findings are rejected with a
    reason, never allowed to crash the run or slip through. Non-orphan
    findings need two DISTINCT citations; quotes must be substantive.
    """
    kept, rejected = [], []
    for f in data["findings"]:
        if not isinstance(f, dict):
            rejected.append({"title": "(malformed)", "_problems": ["finding is not an object"]})
            continue
        problems = []
        if f.get("kind") not in KINDS:
            problems.append(f"unknown kind {f.get('kind')!r}")
        if f.get("severity") not in ("BLOCK", "WARN"):
            problems.append(f"unknown severity {f.get('severity')!r}")
        cites = f.get("citations")
        if not isinstance(cites, list):
            problems.append("citations is not a list")
            cites = []
        need = 1 if f.get("kind") == "ORPHAN_COMMITMENT" else 2
        if len(cites) < need:
            problems.append(f"needs {need} citations, has {len(cites)}")
        seen = set()
        for c in cites:
            if not isinstance(c, dict):
                problems.append("citation is not an object")
                continue
            quote = c.get("quote")
            if not isinstance(quote, str) or len(quote.strip()) < 8:
                problems.append("quote missing or too short to verify")
                continue
            lines = packed.lines.get(c.get("file", ""))
            if lines is None:
                problems.append(f"unknown file {c.get('file')!r}")
                continue
            line = c.get("line")
            if not isinstance(line, int) or isinstance(line, bool):
                problems.append(f"{c['file']}: line is not an integer")
                continue
            if (c["file"], line) in seen:
                problems.append("duplicate citation does not count as both sides")
            seen.add((c["file"], line))
            if not (1 <= line <= len(lines)):
                problems.append(f"{c['file']}:{line} out of range")
                continue
            if quote.strip() not in lines[line - 1]:
                problems.append(f"{c['file']}:{line} quote not on that line")
        (rejected if problems else kept).append({**f, "_problems": problems} if problems else f)
    return {"archive_summary": data.get("archive_summary", ""),
            "findings": kept, "rejected": rejected}
