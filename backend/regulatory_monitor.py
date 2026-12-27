"""Opt-in PDF polling and read-only rollback rehearsal."""
import argparse
import json
import time
from copy import deepcopy
from datetime import datetime
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .compliance import load_legal_review_csv, publication_issue, run_rule_fixtures
from .source_watch import observe

HOSTS = {"consumeraffairs.gov.in", "www.fssai.gov.in", "fssai.gov.in", "lmd.kerala.gov.in"}
LIMIT = 24 * 1024 * 1024


def _endpoint(url):
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.netloc not in HOSTS or parts.query
            or parts.fragment or not parts.path.lower().endswith(".pdf")):
        raise ValueError("Expected a registered government PDF")
    return parts


def _download(url):
    parts = _endpoint(url)
    connection = HTTPSConnection(parts.hostname, timeout=20)
    try:
        connection.request("GET", parts.path, headers={"Accept": "application/pdf"})
        response = connection.getresponse()
        if response.status != 200 or response.headers.get_content_type() != "application/pdf":
            raise ValueError("Unexpected response")
        size = response.length
        if size is not None and size > LIMIT:
            raise ValueError("Oversized PDF")
        body = response.read(LIMIT + 1)
        if len(body) > LIMIT or (size is not None and size != len(body)):
            raise ValueError("Invalid PDF size")
        return body
    except HTTPException as exc:
        raise ValueError("Invalid HTTP response") from exc
    finally:
        connection.close()


def poll(folder, codes, *, enabled=False, interval_hours=None, download=_download):
    """Yield one report per cycle. A missing interval requests a single check."""
    if not enabled:
        yield {"status": "disabled"}
        return
    if interval_hours is not None and not 1 <= interval_hours <= 168:
        raise ValueError("Select a polling interval of 1 to 168 hours")
    register = {r["ID"]: r["Official index"] for r in load_legal_review_csv()}
    groups = {}
    for code in sorted(set(codes)):
        url = register.get(code, "")
        _endpoint(url)
        groups.setdefault(url, []).append(code)
    if not groups:
        raise ValueError("Select at least one source")
    while True:
        results = {}
        for url, members in groups.items():
            try:
                body = download(url)
            except (OSError, ValueError):
                body = None
            for code in members:
                results[code] = observe(folder, code, lambda _, data=body: data, enabled=True)
        yield {"status": "checked", "sources": results, "interval_hours": interval_hours}
        if interval_hours is None:
            return
        time.sleep(interval_hours * 3600)


def rollback_preview(registry, rule_id, version, today):
    """Evaluate a historical definition as an inactive draft without changing the registry."""
    rows = [r for r in registry["items"] if r["rule_id"] == rule_id]
    active = [r for r in rows if r["active"] or r["state"] == "published"]
    if len(active) != 1 or len({r["version"] for r in rows}) != len(rows):
        raise ValueError("Expected one published rule and unique versions")
    current = active[0]
    if (current["state"] != "published" or current["active"] is not True
            or current["approval_status"] not in ("ACTIVE", "APPROVED")):
        raise ValueError("Inconsistent active version")
    target = next((r for r in rows if r["version"] == version), None)
    if (not target or not 0 < version < current["version"] or target["state"] != "superseded"
            or target["approval_status"] != "SUPERSEDED" or target["active"] is not False
            or not target.get("published_at")):
        raise ValueError("Expected a previously published superseded version")
    draft = deepcopy(target["definition"])
    if draft.get("rule_id") != rule_id or draft.get("version") != version:
        raise ValueError("Historical definition mismatch")
    draft.update(active=False, approval_status="PENDING_HUMAN_REVIEW")
    fixtures = run_rule_fixtures(rule_id, rule_override=draft)
    issue = publication_issue(draft, today)
    return {"simulation_only": True, "rule_id": rule_id, "from_version": current["version"],
            "target_version": version, "as_of": today.isoformat(), "technical_issue": issue,
            "fixtures": fixtures, "requires_new_review": True, "activation_allowed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    watch = commands.add_parser("watch")
    watch.add_argument("folder", type=Path)
    watch.add_argument("codes", nargs="+")
    watch.add_argument("--enable", action="store_true")
    watch.add_argument("--interval-hours", type=int)
    preview = commands.add_parser("preview")
    preview.add_argument("registry", type=Path)
    preview.add_argument("rule_id")
    preview.add_argument("version", type=int)
    args = parser.parse_args()
    if args.command == "preview":
        registry = json.loads(args.registry.read_text(encoding="utf-8"))
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        print(json.dumps(rollback_preview(registry, args.rule_id, args.version, today)))
    else:
        for report in poll(args.folder, args.codes, enabled=args.enable, interval_hours=args.interval_hours):
            print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
