import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))

from guardian.audit import parse_findings, verify_citations  # noqa: E402
from guardian.pack import pack  # noqa: E402
from make_mega_archive import build  # noqa: E402
from score import score  # noqa: E402


def test_pack_anchors_and_budget(tmp_path):
    (tmp_path / "a.md").write_text("hello\nworld\n")
    packed = pack(tmp_path)
    assert "@@FILE a.md@@" in packed.text and "2|world" in packed.text
    assert packed.lines["a.md"] == ["hello", "world"]


def test_citation_gate_rejects_hallucination(tmp_path):
    (tmp_path / "a.md").write_text("real line\n")
    packed = pack(tmp_path)
    data = {"archive_summary": "x", "findings": [
        {"kind": "ORPHAN_COMMITMENT", "severity": "WARN", "title": "good",
         "citations": [{"file": "a.md", "line": 1, "quote": "real line"}]},
        {"kind": "CONTRADICTION", "severity": "WARN", "title": "invented",
         "citations": [{"file": "a.md", "line": 1, "quote": "never written"}]},
    ]}
    out = verify_citations(data, packed)
    assert [f["title"] for f in out["findings"]] == ["good"]
    assert out["rejected"][0]["title"] == "invented"


def test_parse_fenced_json():
    data = parse_findings('```json\n{"findings": []}\n```')
    assert data == {"findings": []}


def test_mega_archive_ground_truth_is_consistent(tmp_path):
    build(tmp_path, filler_lines=500)
    truth = json.loads((tmp_path.parent / (tmp_path.name + "-ground-truth.json")).read_text())
    packed = pack(tmp_path)
    # A perfect report citing both sides of every pair scores recall 1.0.
    perfect = {"findings": [
        {"kind": t["kind"], "severity": "WARN", "citations": [{"file": t["a"]["file"], "line": t["a"]["line"], "quote": t["a"]["quote"]},
                       {"file": t["b"]["file"], "line": t["b"]["line"], "quote": t["b"]["quote"]}]}
        for t in truth], "rejected": []}
    verified = verify_citations({"findings": perfect["findings"]}, packed)
    assert verified["rejected"] == []
    assert score(perfect, truth)["pair_recall"] == 1.0
