"""Compare a downloaded demo report with the immutable snapshot passed on stdin."""
import json
import sys
from pathlib import Path

from pypdf import PdfReader


def verify(path, snapshot):
    pages = PdfReader(path).pages
    text = " ".join(" ".join(page.extract_text().split()) for page in pages)
    assert "ANALYSIS / " + snapshot["id"] in text
    assert snapshot["watermark"] in text
    if snapshot["parent_id"]:
        assert snapshot["parent_id"] in text
    summary = "OVERALL RESULT " + snapshot["outcome"]
    for outcome in ("Pass", "Fail", "Warning", "Unverified"):
        summary += f" {outcome} {snapshot['counts'][outcome]}"
    assert summary in text, "PDF summary differs from saved report"
    assert "draft simulation excluded" in text
    assert "draft_simulation_findings" not in text
    assert "Evidence from the supplied panels" in text
    assert any(page.images for page in pages), "Missing evidence images"


if __name__ == "__main__":
    verify(Path(sys.argv[1]), json.load(sys.stdin))
