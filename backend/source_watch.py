"""Offline amendment comparison. No network schedule, rule mutation or automatic approval."""
from datetime import UTC, datetime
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
