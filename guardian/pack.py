"""Pack a whole archive (repo + docs + logs + chat exports) into ONE prompt.

No chunking, no embeddings, no RAG: every file is inlined with stable
``path:line`` anchors so the model can cite both sides of a cross-document
finding, and so we can verify those citations locally afterwards.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

TEXT_EXT = {".md", ".txt", ".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java",
            ".c", ".h", ".cpp", ".rb", ".php", ".json", ".jsonl", ".yaml", ".yml",
            ".toml", ".log", ".csv", ".sh", ".rst", ".html", ".css", ".sql", ".tf"}
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "dist", "build"}
MAX_FILE_BYTES = 2_000_000


@dataclass
class PackedArchive:
    text: str
    files: list[str] = field(default_factory=list)
    lines: dict[str, list[str]] = field(default_factory=dict)  # relpath -> lines
    chars: int = 0

    @property
    def est_tokens(self) -> int:
        # ~4 chars/token is a conservative English/code estimate; reported as estimate.
        return self.chars // 4


def pack(root: str | Path, max_chars: int = 12_000_000) -> PackedArchive:
    """Inline every text file under *root* with ``@@FILE path@@`` + numbered lines.

    ``max_chars`` defaults to ~3M estimated tokens, leaving headroom inside
    Savant's 4M-token window for the instructions and the answer. Files that
    would overflow the budget are listed as omitted, never silently dropped.
    """
    root = Path(root)
    paths = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            p = Path(dirpath) / name
            if "ground-truth" in name or "ground_truth" in name:
                continue  # benchmark answers must never enter the prompt
            if p.suffix.lower() in TEXT_EXT or name in ("Dockerfile", "LICENSE", "Makefile"):
                if p.is_file():  # broken symlinks skipped, never crash the pack
                    paths.append(p)

    out: list[str] = []
    packed = PackedArchive(text="")
    omitted: list[str] = []
    total = 0
    for p in paths:
        rel = str(p.relative_to(root))
        if p.stat().st_size > MAX_FILE_BYTES:
            omitted.append(rel + " (over per-file size cap)")
            continue
        try:
            content = p.read_text(encoding="utf-8", errors="strict")
        except (UnicodeDecodeError, OSError):
            omitted.append(rel + " (unreadable/binary)")
            continue
        lines = content.splitlines()
        numbered = "\n".join(f"{i + 1}|{ln}" for i, ln in enumerate(lines))
        block = f"\n@@FILE {rel}@@\n{numbered}\n@@END {rel}@@\n"
        if total + len(block) > max_chars:
            omitted.append(rel + " (over budget)")
            continue
        out.append(block)
        total += len(block)
        packed.files.append(rel)
        packed.lines[rel] = lines
    if omitted:
        out.append("\n@@OMITTED@@\n" + "\n".join(omitted) + "\n")
    packed.text = "".join(out)
    packed.chars = len(packed.text)
    return packed
