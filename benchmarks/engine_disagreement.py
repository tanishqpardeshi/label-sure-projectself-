"""Paired OCR engine comparison and human-review priority ranking (dev split only).

Safeguards:
- Strictly skips frozen `test` split entries.
- Runs Tesseract and PaddleOCR in separate subprocesses for clean memory isolation.
- Never classifies engine agreement as ground truth.
- Never reports accuracy metrics without independently human-verified labels.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import time
from collections import Counter
from pathlib import Path
from typing import Any

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MANIFEST = REPO_ROOT / ".local" / "open_datasets" / "_eval_manifest_v1.json"
DEFAULT_OUT = REPO_ROOT / ".local" / "open_datasets" / "_engine_disagreement_dev.json"
FINANCIAL_KEYS = frozenset({"mrp", "unit_price", "unit_sale_price"})
DATE_KEYS = frozenset({"manufacture_date", "packing_date", "expiry_date", "use_by", "best_before"})


def score_review_priority(
    primary: dict[str, Any],
    secondary: dict[str, Any] | None,
) -> dict[str, Any]:
    """Rank one image for human review without treating engine agreement as truth."""
    reasons: list[str] = []
    score = 0

    def _field_map(res: dict[str, Any]) -> dict[str, set[str]]:
        out: dict[str, set[str]] = {}
        for f in res.get("extracted_fields") or []:
            k = str(f.get("key") or "").strip()
            v = str(f.get("value") or f.get("raw") or "").strip().casefold()
            if k and v:
                out.setdefault(k, set()).add(v)
        return out

    p_map = _field_map(primary)
    s_map = _field_map(secondary) if secondary else {}
    disagreements: list[dict[str, Any]] = []

    if secondary is not None:
        for k in sorted(set(p_map) | set(s_map)):
            if p_map.get(k) != s_map.get(k):
                disagreements.append(
                    {
                        "field": k,
                        "primary": sorted(p_map.get(k, set())),
                        "secondary": sorted(s_map.get(k, set())),
                    }
                )
        if disagreements:
            score += 30
            reasons.append("engine_disagreement")
        if any(d["field"] in FINANCIAL_KEYS for d in disagreements):
            score += 25
            reasons.append("financial_field_ambiguity")
        if any(d["field"] in DATE_KEYS for d in disagreements):
            score += 20
            reasons.append("date_ambiguity")

    p_conf = primary.get("mean_confidence")
    if p_conf is None or p_conf < 0.70:
        score += 15
        reasons.append("low_confidence")
    if not p_map and not s_map:
        score += 10
        reasons.append("missing_evidence")
    if any(len(vals) > 1 for vals in p_map.values()) or any(len(vals) > 1 for vals in s_map.values()):
        score += 20
        reasons.append("conflicting_values")

    return {
        "image_id": primary["image_id"],
        "priority_score": score,
        "reasons": reasons,
        "disagreements": disagreements,
        "agreement_is_ground_truth": False,
        "verification_status": "PENDING_HUMAN_VERIFICATION",
    }


def _worker_run(engine: str, image_paths: list[dict[str, str]], max_side: int) -> list[dict[str, Any]]:
    """Worker entrypoint executed inside an isolated Python subprocess per engine."""
    from backend.vision import prepare, recognize
    from backend.vision_fields import extract

    os.environ["OCR_ENGINE"] = engine
    if engine == "paddle":
        os.environ.setdefault("PADDLE_MODEL_DIR", str(REPO_ROOT / ".local" / "models" / "paddle"))
        os.environ.setdefault("OCR_LANGUAGES", "eng")
    else:
        os.environ.setdefault("OCR_LANGUAGES", "eng,hin")

    results: list[dict[str, Any]] = []
    for item in image_paths:
        p = Path(item["path"])
        t0 = time.perf_counter()
        raw = p.read_bytes()
        with Image.open(io.BytesIO(raw)) as im:
            if max(im.size) > max_side:
                rgb = im.convert("RGB")
                rgb.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                rgb.save(buf, format="JPEG", quality=92)
                raw = buf.getvalue()
        try:
            png, meta = prepare(raw, p.name)
            ocr = recognize(png, item["image_id"], meta)
            fields = extract([ocr])
            lines = ocr.get("lines") or []
            confs = [ln["confidence"] for ln in lines if isinstance(ln.get("confidence"), (int, float))]
            results.append(
                {
                    "image_id": item["image_id"],
                    "engine": engine,
                    "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                    "line_count": len(lines),
                    "mean_confidence": round(sum(confs) / len(confs), 3) if confs else None,
                    "extracted_fields": [
                        {k: f.get(k) for k in ("key", "value", "raw", "unit", "confidence", "issue")}
                        for f in fields
                    ],
                    "text_preview": " ".join(ln.get("text", "") for ln in lines)[:260],
                }
            )
        except Exception as exc:
            results.append(
                {
                    "image_id": item["image_id"],
                    "engine": engine,
                    "error": f"{type(exc).__name__}: {exc}",
                    "extracted_fields": [],
                    "mean_confidence": None,
                }
            )
    return results


def _run_subprocess(py_bin: Path, engine: str, items: list[dict[str, str]], max_side: int) -> list[dict[str, Any]]:
    payload = json.dumps({"engine": engine, "items": items, "max_side": max_side})
    code = (
        "import json, sys; from benchmarks.engine_disagreement import _worker_run; "
        "p = json.loads(sys.stdin.read()); "
        "print(json.dumps(_worker_run(p['engine'], p['items'], p['max_side'])))"
    )
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT)}
    proc = subprocess.run(
        [str(py_bin), "-c", code],
        input=payload,
        text=True,
        capture_output=True,
        env=env,
        timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"{engine} worker failed ({proc.returncode}): {proc.stderr[-600:]}")
    for line in reversed(proc.stdout.splitlines()):
        if line.strip().startswith("["):
            return json.loads(line)
    raise RuntimeError(f"{engine} worker returned no JSON array.")


def run_comparison(
    *,
    manifest_path: Path = DEFAULT_MANIFEST,
    out_path: Path = DEFAULT_OUT,
    limit: int = 8,
    max_side: int = 1200,
) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    dev_items = [
        {"image_id": e["image_id"], "path": str(REPO_ROOT / e["local_path"])}
        for e in manifest.get("entries", [])
        if e.get("split") == "dev" and e.get("frozen") is False
        and not e.get("exclude_from_tuning") and (REPO_ROOT / e["local_path"]).is_file()
    ][:limit]
    if not dev_items:
        raise RuntimeError("No non-frozen dev-split images available for comparison.")

    tess_py = REPO_ROOT / ".venv" / "bin" / "python"
    paddle_py = REPO_ROOT / ".venv-paddle" / "bin" / "python"
    tess_res = _run_subprocess(tess_py, "tesseract", dev_items, max_side)
    paddle_res: list[dict[str, Any]] | None = None
    paddle_error = None
    if paddle_py.exists() and (REPO_ROOT / ".local" / "models" / "paddle" / "en").exists():
        try:
            paddle_res = _run_subprocess(paddle_py, "paddle", dev_items, max_side)
        except Exception as exc:
            paddle_error = str(exc)

    tess_by_id = {r["image_id"]: r for r in tess_res}
    pad_by_id = {r["image_id"]: r for r in (paddle_res or [])}

    ranked = []
    reason_counts: Counter[str] = Counter()
    for item in dev_items:
        iid = item["image_id"]
        pr = score_review_priority(tess_by_id[iid], pad_by_id.get(iid) if paddle_res else None)
        for reason in pr["reasons"]:
            reason_counts[reason] += 1
        ranked.append(
            {
                **pr,
                "tesseract": tess_by_id[iid],
                "paddle": pad_by_id.get(iid) if paddle_res else None,
            }
        )
    ranked.sort(key=lambda r: (-r["priority_score"], r["image_id"]))

    tess_lats = [r["latency_ms"] for r in tess_res if "latency_ms" in r]
    pad_lats = [r["latency_ms"] for r in (paddle_res or []) if "latency_ms" in r]
    report = {
        "split_used": "dev_only_frozen_test_excluded",
        "images_compared": len(dev_items),
        "max_side": max_side,
        "accuracy_reported": False,
        "accuracy_note": "Agreement is not ground truth. Score independently reviewed corrections separately.",
        "paddle_available": paddle_res is not None,
        "paddle_error": paddle_error,
        "mean_latency_ms": {
            "tesseract": round(sum(tess_lats) / len(tess_lats), 1) if tess_lats else None,
            "paddle": round(sum(pad_lats) / len(pad_lats), 1) if pad_lats else None,
        },
        "review_reason_counts": dict(reason_counts),
        "ranked_queue": ranked,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Paired dev-split OCR disagreement ranker")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--max-side", type=int, default=1200)
    args = parser.parse_args()
    rep = run_comparison(manifest_path=args.manifest, out_path=args.out, limit=args.limit, max_side=args.max_side)
    print(json.dumps({k: v for k, v in rep.items() if k != "ranked_queue"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
