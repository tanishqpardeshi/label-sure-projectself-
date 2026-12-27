"""Scan tracked files, rendered assets, built UI and actual exported reports."""
import io
import os
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image
from pypdf import PdfReader

# Match spelling/spacing variants without embedding restricted labels in source.
labels = r"co[d]e[ _-]*car[t]el|t[e]am[ _-]*26\b|s[i]h[ _-]*[0-9]+|\bps[ _-]*34\b|smart[ _-]*india[ _-]*hack[a]thon"
secrets = (
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|\b(?:gh[pousr]_[a-zA-Z0-9]{32,}"
    r"|AKIA[A-Z0-9]{16}|ls_[a-f0-9]{24}\.[\w-]{32}|ls_session=[a-f0-9]{48})\b"
    r"|(?:password|session_secret|api_key|access_token|secret_access_key|s3_secret_key)\s*[:=]\s*['\"][^'\"\n]{16,}['\"]"
)
patterns = {"label": re.compile(labels, re.I), "credential": re.compile(secrets, re.I)}
hits = set()
seen = set()


def scan(path, text, channel):
    for kind, pattern in patterns.items():
        if pattern.search(text):
            hits.add((path.suffix.lower() == ".pdf", channel, kind))


def pixels(path, image):
    stream = io.BytesIO()
    image.convert("RGB").save(stream, "PNG")
    data = stream.getvalue()
    if data in seen:
        return
    seen.add(data)
    output = subprocess.run(["tesseract", "stdin", "stdout", "-l", "eng"],
                            input=data, capture_output=True, check=True, timeout=45)
    scan(path, output.stdout.decode(), "image OCR")


def check(path):
    data = path.read_bytes()
    scan(path, str(path), "filename")
    scan(path, data.decode("utf-8", "replace"), "raw bytes")
    if b"\0" not in data and re.search(rb"\bs[i]h\b", data, re.I):
        hits.add((path.suffix.lower() == ".pdf", "raw bytes", "label"))
    if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".ico"}:
        with Image.open(path) as image:
            pixels(path, image)
    if path.suffix.lower() == ".pdf":
        reader = PdfReader(io.BytesIO(data))
        scan(path, str(reader.metadata), "PDF metadata")
        for page in reader.pages:
            scan(path, page.extract_text(), "PDF text")
            for asset in page.images:
                pixels(path, asset.image)


if __name__ == "__main__":
    # Grep names only, never repeat matching secrets in CI output.
    grep = subprocess.run(["git", "grep", "-IilE", labels, "--", "."], capture_output=True)
    if grep.returncode not in (0, 1):
        raise SystemExit("Tracked content scan failed")
    if grep.stdout:
        hits.add((False, "tracked text", "label"))
    tracked = [Path(os.fsdecode(p)) for p in subprocess.check_output(["git", "ls-files", "-z"]).split(b"\0") if p]
    built = [p for p in Path("frontend/dist").rglob("*") if p.is_file()]
    reports = list(Path(sys.argv[1]).glob("*.pdf"))
    if not reports or not built:
        raise SystemExit("Build the UI and generate a report before scanning")
    for item in tracked + built + reports:
        check(item)
    if hits:
        for is_pdf, channel, kind in sorted(hits):
            print("Restricted content detected", "PDF" if is_pdf else "asset", channel, kind)
        raise SystemExit("Confidentiality check failed")
    print(f"Zero matches in {len(tracked)} tracked files, {len(built)} build files, "
          f"{len(reports)} exported PDFs, {len(seen)} unique raster images")
