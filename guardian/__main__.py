"""CLI: python -m guardian <archive-dir> [--dry-run] [--out report.json]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .audit import build_prompt, call_savant, parse_findings, verify_citations
from .pack import pack
from .report import render_markdown


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="guardian",
                                 description="Audit an entire archive in ONE SubQ Savant request.")
    ap.add_argument("archive", help="directory to audit (repo/docs/logs, recursively)")
    ap.add_argument("--dry-run", action="store_true",
                    help="pack and report size only; make no API call")
    ap.add_argument("--out", default="guardian-report", help="output prefix (default: guardian-report)")
    ap.add_argument("--max-chars", type=int, default=12_000_000)
    args = ap.parse_args(argv)

    packed = pack(args.archive, max_chars=args.max_chars)
    print(f"packed {len(packed.files)} files, {packed.chars:,} chars, "
          f"~{packed.est_tokens:,} est. tokens (one request, no chunking, no RAG)")
    if args.dry_run:
        Path(args.out + ".prompt.txt").write_text(build_prompt(packed), encoding="utf-8")
        print(f"dry run: prompt written to {args.out}.prompt.txt")
        return 0

    result = call_savant(build_prompt(packed))
    data = verify_citations(parse_findings(result["raw"]), packed)
    data["meta"] = {"model": result["model"], "usage": result["usage"],
                    "files": len(packed.files), "chars": packed.chars,
                    "est_tokens": packed.est_tokens}
    Path(args.out + ".json").write_text(json.dumps(data, indent=2, ensure_ascii=False),
                                        encoding="utf-8")
    Path(args.out + ".md").write_text(render_markdown(data), encoding="utf-8")
    print(f"{len(data['findings'])} verified findings "
          f"({len(data['rejected'])} rejected by citation check) -> {args.out}.md / .json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
