"""Offline amendment comparison. No network schedule, rule mutation or automatic approval."""
import argparse
import json
import re
import subprocess
from datetime import UTC, datetime
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path


def observe(folder: Path, source: str, fetch, *, enabled=False):
    """Use an approved fetch callback. Persist bytes by digest, log status without error bodies."""
    if not enabled:
        return "disabled"
    if not source.isascii() or not source.replace("-", "").isalnum() or len(source) > 64:
        raise ValueError("Invalid source identifier")
    directory = folder / source
    directory.mkdir(parents=True, exist_ok=True)
    log = directory / "observations.tsv"
    previous = None
    if log.exists():
        for line in log.read_text().splitlines():
            digest = line.split("\t")[-1]
            if len(digest) == 64:
                previous = digest
    try:
        body = fetch(source)
        if not isinstance(body, bytes) or not body.startswith(b"%PDF-") or b"%%EOF" not in body[-1024:]:
            raise ValueError("Unexpected response")
    except (OSError, ValueError):
        status, digest = "failed", "-"
    else:
        digest = sha256(body).hexdigest()
        snapshot = directory / digest
        if not snapshot.exists():
            with snapshot.open("xb") as stream:
                stream.write(body)
        if snapshot.read_bytes() != body:
            raise ValueError("Snapshot integrity check failed")
        status = "initial" if not previous else "unchanged" if previous == digest else "review"
    with log.open("a") as stream:
        stream.write(f"{datetime.now(UTC).isoformat()}\t{status}\t{digest}\n")
    return status


def _pdf_text(body):
    return subprocess.run(
        ["pdftotext", "-enc", "UTF-8", "-", "-"], input=body, capture_output=True,
        check=True, timeout=20,
    ).stdout.decode("utf-8")


def _text_diff(before, after, reader):
    try:
        old, new = (reader(body).strip().splitlines() for body in (before, after))
    except (OSError, subprocess.SubprocessError, UnicodeError, ValueError):
        return {"text_status": "unavailable"}
    if not old or not new:
        return {"text_status": "unavailable"}
    diff = list(unified_diff(old, new, fromfile="previous", tofile="current", lineterm=""))
    return {"text_status": "changed" if diff else "same_extracted_text", "diff": diff}


def _affected_versions(items, source):
    """Show each matching version against its immediate predecessor, even across sources."""
    index = {}
    for item in items:
        key = (item["rule_id"], item["version"])
        if key in index or type(key[1]) is not int or key[1] < 1:
            raise ValueError("Invalid or duplicate rule version")
        index[key] = item
    result = []
    for (rule, version), item in sorted(index.items()):
        if item["source_code"] != source:
            continue
        previous = index.get((rule, version - 1))
        entry = {k: item[k] for k in ("rule_id", "version", "state", "approval_status", "active")}
        entry["baseline"] = "first" if version == 1 else "missing"
        if previous:
            entry["baseline"] = version - 1
            old, new = previous["definition"], item["definition"]
            entry["changes"] = {
                k: {"before": old.get(k), "after": new.get(k)}
                for k in sorted(old.keys() | new.keys())
                if k != "version" and (k not in old or k not in new or old[k] != new[k])
            }
        result.append(entry)
    return result


def amendment_report(folder, source, registry, *, reader=_pdf_text):
    """Replay all byte changes, including reversions. Never infer legal approval."""
    if not re.fullmatch(r"(?=.*[A-Za-z0-9])[A-Za-z0-9-]{1,64}", source):
        raise ValueError("Invalid source identifier")
    directory = folder / source
    log = directory / "observations.tsv"
    changes = []
    failures = []
    previous = None
    previous_body = None
    latest = None
    for line in log.read_text(encoding="utf-8").splitlines():
        stamp, status, digest = line.split("\t")
        datetime.fromisoformat(stamp)
        latest = {"observed_at": stamp, "status": status}
        if status == "failed" and digest == "-":
            failures.append(stamp)
            continue
        if not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("Invalid snapshot digest")
        expected = "initial" if not previous else "unchanged" if previous == digest else "review"
        if status != expected:
            raise ValueError("Inconsistent observation history")
        if previous == digest:
            continue
        body = (directory / digest).read_bytes()
        if sha256(body).hexdigest() != digest:
            raise ValueError("Snapshot integrity check failed")
        if previous_body is not None:
            changes.append({"observed_at": stamp, "before": previous, "after": digest,
                            **_text_diff(previous_body, body, reader)})
        previous, previous_body = digest, body
    return {"source_code": source, "latest_observation": latest, "last_good_digest": previous,
            "failed_at": failures, "changes": changes, "review_only": True,
            "referencing_versions": _affected_versions(registry["items"], source)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Offline source and rule version comparison")
    parser.add_argument("folder", type=Path)
    parser.add_argument("source")
    parser.add_argument("registry", type=Path, help="Unfiltered /api/compliance/rules export")
    parser.add_argument("--record-pdf", type=Path, help="Append a manually sourced PDF observation")
    args = parser.parse_args()
    registry = json.loads(args.registry.read_text(encoding="utf-8"))
    if args.record_pdf is not None:
        if not _affected_versions(registry["items"], args.source):
            parser.error("No rule references this source in the supplied export")
        observe(args.folder, args.source, lambda _: args.record_pdf.read_bytes(), enabled=True)
    print(json.dumps(amendment_report(
        args.folder, args.source, registry
    ), indent=2, ensure_ascii=False))
