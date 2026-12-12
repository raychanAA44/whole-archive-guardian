"""Render verified findings as a readable Markdown report."""
from __future__ import annotations


def render_markdown(data: dict) -> str:
    meta = data.get("meta", {})
    out = ["# Whole-Archive Guardian report", ""]
    if meta:
        out.append(f"Model `{meta.get('model')}` · {meta.get('files')} files · "
                   f"{meta.get('chars', 0):,} chars · ~{meta.get('est_tokens', 0):,} est. tokens · "
                   f"usage {meta.get('usage')}")
        out.append("")
    out += [data.get("archive_summary", ""), "",
            f"## Findings ({len(data['findings'])} verified)", ""]
    for i, f in enumerate(data["findings"], 1):
        out.append(f"### {i}. [{f.get('severity', 'WARN')}] {f.get('title', '')} — {f.get('kind', '')}")
        out.append("")
        out.append(f.get("explanation", ""))
        out.append("")
        for c in f.get("citations", []):
            out.append(f"- `{c['file']}:{c['line']}` — “{c['quote']}”")
        out += ["", f"**Next action:** {f.get('next_action', '')}", ""]
    if data.get("rejected"):
        out += [f"## Rejected by citation check ({len(data['rejected'])})", "",
                "These model findings failed local verification (quote not found at the "
                "cited line) and were withheld:", ""]
        for f in data["rejected"]:
            out.append(f"- {f.get('title', '')}: {'; '.join(f.get('_problems', []))}")
        out.append("")
    return "\n".join(out)
