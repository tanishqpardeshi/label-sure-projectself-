"""Reproducible open packaging dataset acquisition, quality gating, cross-dataset deduplication,
field coverage analysis, OCR pre-annotation, and leak-free evaluation manifest generation.

Key safeguards:
- Raw images, CSVs, and archives live strictly outside Git (default: `.local/open_datasets/`).
- Enforces licence allowlisting (never downloads `UNRESOLVED_IMAGE_RIGHTS` unless `audit_only=True`).
- Never bypasses access walls (e.g. OFF account-gated search returns HTTP 503 and is skipped).
- Keeps Open Food Facts-derived sources clustered in a single independence group (`openfoodfacts_ecosystem`).
- Stamps every OCR pre-annotation as `PENDING_HUMAN_VERIFICATION`; never auto-approves ground truth.
- Never infers statutory compliance from community-contributed product metadata.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PIL import Image, UnidentifiedImageError

from backend.vision import prepare, recognize
from backend.vision_fields import extract as extract_fields
from backend.vision_multi import hamming_distance, image_fingerprint
from backend.vision_preprocess import assess_quality

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT_DIR = REPO_ROOT / ".local" / "open_datasets"
DEFAULT_USER_AGENT = "LabelSure-Research/0.1 (packaging-label-audit; non-commercial-research)"

PACKSENSE_REPO = "PackSense/packsense-india"
PACKSENSE_REVISION = "dd615fb15e86007f99c73b70d9ed5e3628d67250"
PACKSENSE_CSV_NAME = "india_products.csv"
PACKSENSE_CSV_SHA256 = "8e1fc5fbca1618659acf7a26baa22bbabc6c6b6772a03ec04dbf2e830cfeaa70"
PACKSENSE_CSV_URL = (
    f"https://huggingface.co/datasets/{PACKSENSE_REPO}/resolve/"
    f"{PACKSENSE_REVISION}/{PACKSENSE_CSV_NAME}"
)

OFF_S3_BASE = "https://openfoodfacts-images.s3.eu-west-3.amazonaws.com"
OFF_PRODUCT_API = "https://world.openfoodfacts.org/api/v2/product/{barcode}.json"
S3_NS = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}

ALLOWED_LICENSES = frozenset({"ODbL-1.0", "DbCL-1.0", "CC-BY-SA-3.0", "CC-BY-4.0", "CC0-1.0"})

SOURCE_REGISTRY: dict[str, dict[str, Any]] = {
    "packsense_india": {
        "name": "PackSense India Product Catalogue",
        "url": "https://huggingface.co/datasets/PackSense/packsense-india",
        "revision": PACKSENSE_REVISION,
        "data_license": "ODbL-1.0",
        "content_license": "DbCL-1.0",
        "image_license": "NONE_INCLUDED",
        "independence_group": "openfoodfacts_ecosystem",
        "indian_relevance": "high_indian_catalogue",
        "attribution": (
            "Contains data from Open Food Facts (https://openfoodfacts.org), available under "
            "the Open Database License (ODbL-1.0). Packaged via PackSense India release 2026-12-03."
        ),
    },
    "openfoodfacts_images": {
        "name": "Open Food Facts Images (AWS Open Data)",
        "url": "https://registry.opendata.aws/openfoodfacts-images/",
        "docs_url": "https://openfoodfacts.github.io/openfoodfacts-server/api/how-to-download-images/",
        "revision": "rolling_s3_snapshot",
        "data_license": "ODbL-1.0",
        "image_license": "CC-BY-SA-3.0",
        "independence_group": "openfoodfacts_ecosystem",
        "indian_relevance": "high_via_890_barcodes",
        "attribution": (
            "Product images (c) Open Food Facts contributors, licensed under CC BY-SA 3.0 "
            "(https://creativecommons.org/licenses/by-sa/3.0/). Source: https://world.openfoodfacts.org"
        ),
    },
    "openfoodfacts_nutrition_detection": {
        "name": "Open Food Facts Nutrition Table Detection",
        "url": "https://huggingface.co/datasets/openfoodfacts/nutrition-table-detection",
        "revision": "d59dcee85ecb44831831a85f7b345501db2b4071",
        "data_license": "CC-BY-SA-3.0",
        "image_license": "CC-BY-SA-3.0",
        "independence_group": "openfoodfacts_ecosystem",
        "indian_relevance": "low_global_food",
        "attribution": (
            "Open Food Facts Nutrition table detection dataset, licensed under CC BY-SA 3.0. "
            "Derived from Open Food Facts images (not independent from PackSense/OFF)."
        ),
    },
    "hf_legal_metrology": {
        "name": "LegalMetrologyDataset (Hugging Face)",
        "url": "https://huggingface.co/datasets/arnavgrao/LegalMetrologyDataset",
        "revision": "93082956d77a52ef105e81711f904e7c535fac31",
        "data_license": "MIT_CARD_UNRESOLVED_IMAGES",
        "image_license": "UNRESOLVED_IMAGE_RIGHTS",
        "independence_group": "hf_legal_metrology",
        "indian_relevance": "high_indian_ecommerce",
        "attribution": (
            "MIT repository card; underlying 608 Flipkart-style and 186 camera/WhatsApp images "
            "carry UNRESOLVED_IMAGE_RIGHTS and are blocked from redistribution/model release."
        ),
    },
    "mendeley_food_packaging_ocr": {
        "name": "Food Packaging OCR Dataset (Mendeley Data v2)",
        "url": "https://data.mendeley.com/datasets/3cpx2fmn3r/2",
        "doi": "10.17632/3cpx2fmn3r.2",
        "revision": "v2_2026-06-15",
        "data_license": "CC-BY-4.0",
        "image_license": "CC-BY-4.0_WITH_THIRD_PARTY_CAVEAT",
        "independence_group": "mendeley_food_packaging_ocr",
        "indian_relevance": "medium_general_food",
        "attribution": (
            "Chia Zi Qi (Multimedia University, 2026). Food Packaging OCR Dataset, Version 2. "
            "Mendeley Data. DOI: 10.17632/3cpx2fmn3r.2. CC BY 4.0 (verify third-party packaging marks)."
        ),
    },
    "expdate_kist": {
        "name": "ExpDate Dataset (KIST)",
        "url": "https://felizang.github.io/expdate/index_dataset.html",
        "revision": "products_real_v1",
        "data_license": "CC-BY-4.0",
        "image_license": "CC-BY-4.0",
        "independence_group": "expdate_kist",
        "indian_relevance": "medium_expiry_dates",
        "attribution": (
            "Seker, A. C., & Ahn, S. C. (2022). Korea Institute of Science and Technology (KIST). "
            "Expert Systems with Applications, 203, 117310. Licensed under CC BY 4.0."
        ),
    },
    "keetly_core_65": {
        "name": "Keetly Core 65 (own photography)",
        "url": "https://github.com/kritikachugh/keetly_datasets",
        "revision": "main_2026-08-05",
        "data_license": "CC0-1.0",
        "image_license": "CC0-1.0",
        "independence_group": "keetly_cc0_core",
        "indian_relevance": "low_us_grocery",
        "attribution": (
            "Keetly Product Dataset (own photography subset, 65 US grocery products). "
            "CC0 1.0 Universal (public domain; credit appreciated)."
        ),
    },
    "keetly_full_200_off_subset": {
        "name": "Keetly Full 200 (135 OFF-derived rows)",
        "url": "https://github.com/kritikachugh/keetly_datasets",
        "revision": "main_2026-08-05",
        "data_license": "ODbL-1.0",
        "content_license": "DbCL-1.0",
        "image_license": "CC-BY-SA-3.0",
        "independence_group": "openfoodfacts_ecosystem",
        "indian_relevance": "low_us_grocery",
        "attribution": (
            "Contains information from Open Food Facts (ODbL-1.0); images CC BY-SA 3.0. "
            "Not independent from PackSense/OFF."
        ),
    },
}

FIELD_COVERAGE_KEYS: tuple[str, ...] = (
    "mrp",
    "net_quantity",
    "product_name",
    "manufacturer",
    "packer",
    "importer",
    "manufacture_date",
    "expiry_date",
    "best_before",
    "batch",
    "consumer_care",
    "country_of_origin",
    "unit_sale_price",
    "fssai_license",
    "ingredients",
    "nutrition_information",
    "barcode",
)

_OCR_TO_COVERAGE_MAP: dict[str, str] = {
    "mrp": "mrp",
    "net_quantity": "net_quantity",
    "product_name": "product_name",
    "manufacturer": "manufacturer",
    "packer": "packer",
    "importer": "importer",
    "manufacture_date": "manufacture_date",
    "packing_date": "manufacture_date",
    "expiry_date": "expiry_date",
    "use_by": "expiry_date",
    "best_before": "best_before",
    "batch": "batch",
    "consumer_care": "consumer_care",
    "consumer_contact": "consumer_care",
    "consumer_care_phone": "consumer_care",
    "consumer_care_email": "consumer_care",
    "country_of_origin": "country_of_origin",
    "origin": "country_of_origin",
    "unit_sale_price": "unit_sale_price",
    "unit_price": "unit_sale_price",
    "fssai": "fssai_license",
    "fssai_license": "fssai_license",
    "ingredients": "ingredients",
    "nutrition": "nutrition_information",
    "barcode": "barcode",
}

_INGREDIENTS_RE = re.compile(r"\b(?:ingredients?|सामग्री|contains)\b", re.IGNORECASE)
_NUTRITION_RE = re.compile(
    r"\b(?:nutrition(?:al)?\s*(?:facts?|information|value)|energy|protein|carbohydrate|kcal|saturated\s*fat|sodium)\b",
    re.IGNORECASE,
)
_FSSAI_RE = re.compile(r"\bfssai\b|\blic\.?\s*no\.?\s*[:\-]?\s*([12]\d{13})\b", re.IGNORECASE)
_ORIGIN_RE = re.compile(
    r"\b(?:country\s+of\s+origin|made\s+in\s+[a-z]+|product\s+of\s+[a-z]+)\b", re.IGNORECASE
)
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_FULL_IMG_RE = re.compile(r"/(\d+)\.jpg$", re.IGNORECASE)
_RESIZED_IMG_RE = re.compile(r"/(\d+)\.(\d+)\.jpg$", re.IGNORECASE)
_BACKOFF_STATUSES = frozenset({429, 500, 502, 503, 504})


class LicenseRejectedError(RuntimeError):
    """Raised when attempting to acquire a source without a permitted licence."""


class ChecksumMismatchError(RuntimeError):
    """Raised when a downloaded file fails expected SHA-256 verification."""


class StorageLimitExceededError(RuntimeError):
    """Raised when downloading would exceed the configured storage cap."""


class _UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def check_license_allowed(source_id: str, *, audit_only: bool = False) -> dict[str, Any]:
    """Validate that a registered source carries an approved licence before download."""
    entry = SOURCE_REGISTRY.get(source_id)
    if entry is None:
        raise LicenseRejectedError(f"Unknown dataset source: {source_id}")
    if audit_only:
        return entry
    data_lic = entry.get("data_license", "")
    img_lic = entry.get("image_license", "")
    if data_lic not in ALLOWED_LICENSES:
        raise LicenseRejectedError(
            f"Source {source_id!r} data licence {data_lic!r} is not in allowed licences."
        )
    if img_lic not in ("NONE_INCLUDED", *ALLOWED_LICENSES):
        raise LicenseRejectedError(
            f"Source {source_id!r} image licence {img_lic!r} is not permitted for acquisition."
        )
    return entry


def normalize_barcode(barcode: str | None) -> str:
    """Keep digits only for canonical matching."""
    if not barcode:
        return ""
    return re.sub(r"\D+", "", str(barcode))


def canonical_gtin(barcode: str | None) -> str:
    """Strip leading zeroes for cross-dataset EAN/UPC equivalence."""
    digits = normalize_barcode(barcode)
    return digits.lstrip("0") or ("0" if digits else "")


def off_barcode_prefix(barcode: str) -> str:
    """Compute official Open Food Facts S3 directory prefix for a barcode.

    Codes with <=8 digits live at `data/{code}/`. Longer codes split as `3/3/3/rest`.
    """
    code = normalize_barcode(barcode)
    if not code or len(code) < 4 or len(code) > 18:
        raise ValueError(f"Invalid barcode for OFF S3 path: {barcode!r}")
    if len(code) <= 8:
        return f"data/{code}/"
    return f"data/{code[:3]}/{code[3:6]}/{code[6:9]}/{code[9:]}/"


def parse_s3_list_xml(xml_bytes: bytes) -> list[dict[str, Any]]:
    """Parse S3 ListObjectsV2 XML into [{key, size, etag}, ...]."""
    root = ET.fromstring(xml_bytes)
    items: list[dict[str, Any]] = []
    for node in root.findall("s3:Contents", S3_NS):
        key = node.findtext("s3:Key", "", S3_NS)
        size_txt = node.findtext("s3:Size", "0", S3_NS)
        etag = (node.findtext("s3:ETag", "", S3_NS) or "").strip('"')
        if key:
            items.append({"key": key, "size": int(size_txt or 0), "etag": etag})
    return items


def select_off_image_keys(
    entries: list[dict[str, Any]],
    *,
    max_images: int = 4,
    max_file_bytes: int = 4 * 1024 * 1024,
    prefer_full: bool = True,
) -> list[dict[str, Any]]:
    """Select distinct panel images from OFF S3 listing, skipping .100/.200 thumbnails."""
    by_num: dict[int, dict[str, list[dict[str, Any]]]] = defaultdict(
        lambda: {"full": [], "400": []}
    )
    for item in entries:
        key = item["key"]
        size = int(item.get("size", 0))
        if size <= 0 or size > max_file_bytes:
            continue
        m_full = _FULL_IMG_RE.search(key)
        if m_full:
            by_num[int(m_full.group(1))]["full"].append(item)
            continue
        m_res = _RESIZED_IMG_RE.search(key)
        if m_res and m_res.group(2) == "400":
            by_num[int(m_res.group(1))]["400"].append(item)

    chosen: list[dict[str, Any]] = []
    for img_num in sorted(by_num):
        bucket = by_num[img_num]
        pick = None
        variant = ""
        if prefer_full and bucket["full"]:
            pick, variant = bucket["full"][0], "full"
        elif bucket["400"]:
            pick, variant = bucket["400"][0], "400"
        elif bucket["full"]:
            pick, variant = bucket["full"][0], "full"
        if pick is not None:
            chosen.append({**pick, "image_num": str(img_num), "variant": variant})
        if len(chosen) >= max_images:
            break
    return chosen


def infer_panel_type(
    image_num: str,
    selected_images: dict[str, Any] | None = None,
    product_images: dict[str, Any] | None = None,
) -> str:
    """Map an OFF image number to a LabelSure panel label using `images` imgid or numeric URL."""
    target = str(image_num)
    if product_images and isinstance(product_images, dict):
        for role_prefix, panel in (
            ("front", "Front"),
            ("ingredients", "Back"),
            ("nutrition", "Back"),
            ("packaging", "Side"),
        ):
            for key, meta in product_images.items():
                if (
                    isinstance(meta, dict)
                    and str(key).startswith(f"{role_prefix}_")
                    and str(meta.get("imgid", "")) == target
                ):
                    return panel
    if not selected_images or not target.isdigit():
        return "Unknown"
    for role, panel in (
        ("front", "Front"),
        ("ingredients", "Back"),
        ("nutrition", "Back"),
        ("packaging", "Side"),
    ):
        role_data = selected_images.get(role) or {}
        if not isinstance(role_data, dict):
            continue
        for size_map in role_data.values():
            if not isinstance(size_map, dict):
                continue
            for url in size_map.values():
                if isinstance(url, str) and re.search(rf"/{re.escape(target)}\.", url):
                    return panel
    return "Unknown"


def detect_script(text: str) -> str:
    """Classify OCR text as en, hi, mixed, or unknown."""
    has_dev = bool(_DEVANAGARI_RE.search(text or ""))
    has_lat = bool(_LATIN_RE.search(text or ""))
    if has_dev and has_lat:
        return "mixed"
    if has_dev:
        return "hi"
    if has_lat:
        return "en"
    return "unknown"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


class ResumableFetcher:
    """Rate-limited HTTP downloader with exponential backoff, .part resume, and storage cap."""

    def __init__(
        self,
        *,
        user_agent: str = DEFAULT_USER_AGENT,
        min_interval_s: float = 0.15,
        timeout_s: float = 20.0,
        max_retries: int = 3,
        max_total_bytes: int = 500 * 1024 * 1024,
        max_file_bytes: int = 12 * 1024 * 1024,
        opener=None,
        sleep_fn=time.sleep,
        clock_fn=time.monotonic,
    ) -> None:
        self.user_agent = user_agent
        self.min_interval_s = min_interval_s
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.max_total_bytes = max_total_bytes
        self.max_file_bytes = max_file_bytes
        self._opener = opener or urllib.request.urlopen
        self._sleep = sleep_fn
        self._clock = clock_fn
        self._last_req_at = 0.0
        self.bytes_downloaded = 0
        self.request_count = 0
        self.cache_hits = 0
        self.failures: list[dict[str, Any]] = []

    def _pace(self) -> None:
        if self.min_interval_s <= 0:
            return
        elapsed = self._clock() - self._last_req_at
        if self._last_req_at > 0 and elapsed < self.min_interval_s:
            self._sleep(self.min_interval_s - elapsed)
        self._last_req_at = self._clock()

    def _record_failure(self, url: str, reason: str, status: int | None = None) -> None:
        self.failures.append(
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "url": url,
                "status": status,
                "reason": reason,
            }
        )

    def fetch_bytes(self, url: str, *, allow_not_found: bool = False) -> tuple[int, bytes]:
        """GET bytes with polite pacing and exponential backoff on 429/5xx."""
        for attempt in range(self.max_retries + 1):
            self._pace()
            self.request_count += 1
            req = urllib.request.Request(url, headers={"User-Agent": self.user_agent})
            try:
                with self._opener(req, timeout=self.timeout_s) as resp:
                    status = int(getattr(resp, "status", 200))
                    data = resp.read(self.max_file_bytes + 1)
                    if len(data) > self.max_file_bytes:
                        raise StorageLimitExceededError(
                            f"Response exceeded max_file_bytes={self.max_file_bytes}"
                        )
                    return status, data
            except urllib.error.HTTPError as exc:
                code = int(exc.code)
                if allow_not_found and code == 404:
                    return 404, b""
                if code in _BACKOFF_STATUSES and attempt < self.max_retries:
                    retry_after = exc.headers.get("Retry-After") if exc.headers else None
                    delay = (
                        float(retry_after)
                        if retry_after and retry_after.isdigit()
                        else (0.5 * (2**attempt))
                    )
                    self._sleep(min(delay, 10.0))
                    continue
                self._record_failure(url, f"HTTP {code}", status=code)
                return code, b""
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt < self.max_retries:
                    self._sleep(min(0.5 * (2**attempt), 10.0))
                    continue
                self._record_failure(url, f"{type(exc).__name__}: {exc}")
                return -1, b""
        return -1, b""

    def download_to_file(
        self,
        url: str,
        dest: Path,
        *,
        expected_sha256: str | None = None,
    ) -> dict[str, Any]:
        """Download `url` to `dest` with `.part` resumption, checksum validation, and storage cap."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            actual = sha256_file(dest)
            if expected_sha256 and actual != expected_sha256.lower():
                dest.unlink()
            else:
                self.cache_hits += 1
                return {
                    "path": str(dest),
                    "sha256": actual,
                    "bytes": dest.stat().st_size,
                    "cached": True,
                    "resumed": False,
                }

        part = dest.with_suffix(dest.suffix + ".part")
        resumed = False

        for attempt in range(self.max_retries + 1):
            existing_bytes = part.stat().st_size if part.exists() else 0
            if self.bytes_downloaded + existing_bytes > self.max_total_bytes:
                raise StorageLimitExceededError(
                    f"Download would exceed max_total_bytes={self.max_total_bytes}"
                )
            headers = {"User-Agent": self.user_agent}
            if existing_bytes > 0:
                headers["Range"] = f"bytes={existing_bytes}-"
            self._pace()
            self.request_count += 1
            req = urllib.request.Request(url, headers=headers)
            try:
                with self._opener(req, timeout=self.timeout_s) as resp:
                    status = int(getattr(resp, "status", 200))
                    if status == 206 and existing_bytes > 0:
                        mode = "ab"
                        resumed = True
                    else:
                        mode = "wb"
                        existing_bytes = 0
                    written = existing_bytes
                    with part.open(mode) as fh:
                        while True:
                            chunk = resp.read(1 << 15)
                            if not chunk:
                                break
                            written += len(chunk)
                            self.bytes_downloaded += len(chunk)
                            if written > self.max_file_bytes:
                                raise StorageLimitExceededError(
                                    f"File exceeded max_file_bytes={self.max_file_bytes}"
                                )
                            if self.bytes_downloaded > self.max_total_bytes:
                                raise StorageLimitExceededError(
                                    f"Storage cap exceeded max_total_bytes={self.max_total_bytes}"
                                )
                            fh.write(chunk)
                break
            except urllib.error.HTTPError as exc:
                code = int(exc.code)
                if code == 416 and part.exists():
                    # Range unsatisfiable: restart cleanly.
                    part.unlink()
                    continue
                if code in _BACKOFF_STATUSES and attempt < self.max_retries:
                    delay = min(0.5 * (2**attempt), 10.0)
                    self._sleep(delay)
                    continue
                self._record_failure(url, f"HTTP {code}", status=code)
                raise RuntimeError(f"Download failed with HTTP {code}: {url}") from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt < self.max_retries:
                    self._sleep(min(0.5 * (2**attempt), 10.0))
                    continue
                self._record_failure(url, f"{type(exc).__name__}: {exc}")
                raise RuntimeError(f"Download failed: {exc}") from exc

        actual = sha256_file(part)
        if expected_sha256 and actual != expected_sha256.lower():
            part.unlink(missing_ok=True)
            self._record_failure(url, f"SHA-256 mismatch: expected {expected_sha256}, got {actual}")
            raise ChecksumMismatchError(
                f"SHA-256 mismatch for {dest.name}: expected {expected_sha256}, got {actual}"
            )
        part.replace(dest)
        return {
            "path": str(dest),
            "sha256": actual,
            "bytes": dest.stat().st_size,
            "cached": False,
            "resumed": resumed,
        }


def validate_image_bytes(data: bytes) -> dict[str, Any]:
    """Verify image integrity, compute SHA-256 + dHash, and run existing quality assessment."""
    if not data:
        return {"valid": False, "error": "empty_file"}
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        with Image.open(io.BytesIO(data)) as opened:
            opened.load()
            rgb = opened.convert("RGB")
            quality = assess_quality(rgb)
            fp = image_fingerprint(data)
            return {
                "valid": True,
                "sha256": fp["sha256"],
                "dhash": fp["dhash"],
                "format": opened.format or "JPEG",
                "quality": quality,
            }
    except (OSError, UnidentifiedImageError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        return {"valid": False, "error": f"{type(exc).__name__}: {exc}"}


class PackSenseAdapter:
    """Adapter for the pinned PackSense India product catalogue (derived from Open Food Facts)."""

    source_id = "packsense_india"

    def __init__(self, out_dir: Path, fetcher: ResumableFetcher) -> None:
        self.out_dir = out_dir / "packsense_india"
        self.fetcher = fetcher

    def fetch_catalogue(self) -> dict[str, Any]:
        meta = check_license_allowed(self.source_id)
        dest = self.out_dir / PACKSENSE_CSV_NAME
        info = self.fetcher.download_to_file(
            PACKSENSE_CSV_URL,
            dest,
            expected_sha256=PACKSENSE_CSV_SHA256,
        )
        return {**info, "source_id": self.source_id, "revision": meta["revision"], "license": meta["data_license"]}

    @staticmethod
    def select_indian_candidates(
        csv_path: Path,
        *,
        limit: int = 50,
        require_gs1_890: bool = True,
        allowed_statuses: tuple[str, ...] = ("confirmed_exists", "present_in_snapshot"),
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Read PackSense CSV and deterministically select Indian packaged product candidates."""
        total_rows = 0
        gs1_890_rows = 0
        status_counts: Counter[str] = Counter()
        candidates: list[dict[str, Any]] = []
        seen_gtin: set[str] = set()

        with csv_path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                total_rows += 1
                status = (row.get("existence_status") or "").strip()
                status_counts[status] += 1
                code = normalize_barcode(row.get("code"))
                if not code:
                    continue
                if code.startswith("890"):
                    gs1_890_rows += 1
                if require_gs1_890 and not code.startswith("890"):
                    continue
                if allowed_statuses and status not in allowed_statuses:
                    continue
                if not (row.get("product_name") or "").strip():
                    continue
                gtin = canonical_gtin(code)
                if gtin in seen_gtin:
                    continue
                seen_gtin.add(gtin)
                # Score rows that carry richer community metadata so pilot covers diverse fields.
                richness = sum(
                    1
                    for k in ("brands", "quantity_amount", "categories_tags", "labels_tags", "allergens_tags")
                    if (row.get(k) or "").strip()
                )
                candidates.append(
                    {
                        "code": code,
                        "canonical_gtin": gtin,
                        "product_name": (row.get("product_name") or "").strip(),
                        "brands": (row.get("brands") or "").strip(),
                        "quantity_amount": (row.get("quantity_amount") or "").strip(),
                        "quantity_unit": (row.get("quantity_unit") or "").strip(),
                        "categories_tags": (row.get("categories_tags") or "").strip(),
                        "labels_tags": (row.get("labels_tags") or "").strip(),
                        "allergens_tags": (row.get("allergens_tags") or "").strip(),
                        "existence_status": status,
                        "metadata_richness": richness,
                        "source_id": PackSenseAdapter.source_id,
                        "independence_group": SOURCE_REGISTRY[PackSenseAdapter.source_id]["independence_group"],
                        "source_url": f"https://world.openfoodfacts.org/product/{code}",
                    }
                )

        # Deterministic ordering: prefer confirmed_exists, richer metadata, then barcode ascending.
        status_rank = {"confirmed_exists": 0, "present_in_snapshot": 1}
        candidates.sort(
            key=lambda r: (status_rank.get(r["existence_status"], 9), -r["metadata_richness"], r["code"])
        )
        summary = {
            "total_csv_rows": total_rows,
            "gs1_890_rows": gs1_890_rows,
            "existence_status_counts": dict(status_counts),
            "eligible_indian_candidates": len(candidates),
            "selected_limit": limit,
        }
        return candidates[:limit], summary


class OpenFoodFactsS3Adapter:
    """Adapter for anonymous Open Food Facts AWS Open Data S3 images + product JSON."""

    source_id = "openfoodfacts_images"

    def __init__(self, out_dir: Path, fetcher: ResumableFetcher, *, fetch_product_json: bool = True) -> None:
        self.out_dir = out_dir / "openfoodfacts_images"
        self.fetcher = fetcher
        self.fetch_product_json = fetch_product_json

    def list_product_images(self, barcode: str) -> list[dict[str, Any]]:
        check_license_allowed(self.source_id)
        prefix = off_barcode_prefix(barcode)
        url = f"{OFF_S3_BASE}/?list-type=2&prefix={prefix}&max-keys=50"
        status, body = self.fetcher.fetch_bytes(url)
        if status != 200 or not body:
            return []
        try:
            return parse_s3_list_xml(body)
        except ET.ParseError:
            self.fetcher._record_failure(url, "Invalid S3 ListObjectsV2 XML", status=status)
            return []

    def fetch_product_meta(self, barcode: str) -> dict[str, Any]:
        if not self.fetch_product_json:
            return {}
        code = normalize_barcode(barcode)
        cache_path = self.out_dir / "meta" / f"{code}.json"
        if cache_path.exists():
            try:
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                if isinstance(cached, dict) and "images" in cached:
                    return cached
            except (json.JSONDecodeError, OSError):
                pass
        url = OFF_PRODUCT_API.format(barcode=code) + "?fields=code,product_name,brands,quantity,categories,images,selected_images,countries_tags,lang"
        status, body = self.fetcher.fetch_bytes(url, allow_not_found=True)
        if status != 200 or not body:
            return {}
        try:
            data = json.loads(body).get("product") or {}
        except (json.JSONDecodeError, AttributeError):
            return {}
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return data

    def acquire_product(
        self,
        candidate: dict[str, Any],
        *,
        max_images_per_product: int = 3,
    ) -> dict[str, Any]:
        check_license_allowed(self.source_id)
        code = candidate["code"]
        listing = self.list_product_images(code)
        selected = select_off_image_keys(listing, max_images=max_images_per_product)
        product_meta = self.fetch_product_meta(code) if selected else {}
        sel_images = product_meta.get("selected_images") if isinstance(product_meta, dict) else {}
        prod_images = product_meta.get("images") if isinstance(product_meta, dict) else {}

        images_out: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []
        for item in selected:
            key = item["key"]
            img_num = item["image_num"]
            url = f"{OFF_S3_BASE}/{key}"
            dest = self.out_dir / "images" / code / f"{img_num}_{item['variant']}.jpg"
            try:
                dl = self.fetcher.download_to_file(url, dest)
            except (StorageLimitExceededError, ChecksumMismatchError, RuntimeError) as exc:
                rejected.append({"key": key, "reason": str(exc)})
                if isinstance(exc, StorageLimitExceededError):
                    raise
                continue
            raw = dest.read_bytes()
            check = validate_image_bytes(raw)
            if not check["valid"]:
                dest.unlink(missing_ok=True)
                rejected.append({"key": key, "reason": f"corrupt_image: {check['error']}"})
                continue
            panel = infer_panel_type(img_num, sel_images, prod_images)
            images_out.append(
                {
                    "image_id": f"off-{code}-{img_num}",
                    "barcode": code,
                    "canonical_gtin": candidate["canonical_gtin"],
                    "source_id": self.source_id,
                    "independence_group": SOURCE_REGISTRY[self.source_id]["independence_group"],
                    "license": SOURCE_REGISTRY[self.source_id]["image_license"],
                    "source_url": f"https://world.openfoodfacts.org/product/{code}",
                    "image_url": url,
                    "s3_key": key,
                    "variant": item["variant"],
                    "local_path": str(dest.relative_to(REPO_ROOT)),
                    "bytes": dl["bytes"],
                    "cached": dl["cached"],
                    "resumed": dl["resumed"],
                    "sha256": check["sha256"],
                    "dhash": check["dhash"],
                    "format": check["format"],
                    "panel": panel,
                    "quality": check["quality"],
                    "usable": bool(check["quality"]["suitable"]),
                    "attribution": SOURCE_REGISTRY[self.source_id]["attribution"],
                }
            )
        return {
            "product": {
                **candidate,
                "off_api_name": product_meta.get("product_name") or "",
                "off_api_brands": product_meta.get("brands") or "",
                "off_api_quantity": product_meta.get("quantity") or "",
                "off_api_lang": product_meta.get("lang") or "",
                "off_api_countries": product_meta.get("countries_tags") or [],
            },
            "images_listed": len(listing),
            "images": images_out,
            "rejected": rejected,
        }


def analyze_cross_dataset_overlaps(
    acquired_images: list[dict[str, Any]],
    *,
    hf_split_manifest: Path | None = None,
    near_dup_distance: int = 6,
) -> dict[str, Any]:
    """Check SHA-256, dHash<=6, and canonical GTIN overlaps within acquired data and vs HF LM dataset."""
    within_sha: dict[str, list[str]] = defaultdict(list)
    within_gtin: dict[str, list[str]] = defaultdict(list)
    within_near_pairs: list[dict[str, Any]] = []

    for rec in acquired_images:
        within_sha[rec["sha256"]].append(rec["image_id"])
        gtin = canonical_gtin(rec.get("barcode"))
        if gtin:
            within_gtin[gtin].append(rec["image_id"])

    for i in range(len(acquired_images)):
        a = acquired_images[i]
        for j in range(i + 1, len(acquired_images)):
            b = acquired_images[j]
            if a["sha256"] == b["sha256"]:
                continue
            dist = hamming_distance(a["dhash"], b["dhash"])
            if dist <= near_dup_distance:
                within_near_pairs.append(
                    {
                        "a": a["image_id"],
                        "b": b["image_id"],
                        "same_product": a["barcode"] == b["barcode"],
                        "distance": dist,
                    }
                )

    cross_hf = {
        "compared_against_hf_images": 0,
        "exact_sha256_overlaps": [],
        "canonical_gtin_overlaps": [],
        "near_dup_le6_pairs": [],
        "available": False,
    }
    if hf_split_manifest and hf_split_manifest.exists():
        hf_data = json.loads(hf_split_manifest.read_text(encoding="utf-8"))
        hf_entries = hf_data.get("entries") or []
        cross_hf["available"] = True
        cross_hf["compared_against_hf_images"] = len(hf_entries)
        hf_by_sha = defaultdict(list)
        hf_by_gtin = defaultdict(list)
        for e in hf_entries:
            hf_by_sha[e["sha256"]].append(e["image_path"])
            g = canonical_gtin(e.get("ean"))
            if g:
                hf_by_gtin[g].append(e["image_path"])
        for rec in acquired_images:
            if rec["sha256"] in hf_by_sha:
                cross_hf["exact_sha256_overlaps"].append(
                    {"image_id": rec["image_id"], "hf_paths": hf_by_sha[rec["sha256"]]}
                )
            g = canonical_gtin(rec.get("barcode"))
            if g and g in hf_by_gtin:
                cross_hf["canonical_gtin_overlaps"].append(
                    {"image_id": rec["image_id"], "gtin": g, "hf_paths": hf_by_gtin[g]}
                )
            for e in hf_entries:
                dist = hamming_distance(rec["dhash"], e["dhash"])
                if dist <= near_dup_distance and rec["sha256"] != e["sha256"]:
                    cross_hf["near_dup_le6_pairs"].append(
                        {
                            "image_id": rec["image_id"],
                            "hf_path": e["image_path"],
                            "distance": dist,
                        }
                    )

    return {
        "within_exact_duplicate_groups": [v for v in within_sha.values() if len(v) > 1],
        "within_near_dup_le6_pairs": within_near_pairs,
        "within_product_multi_image_gtins": sum(1 for v in within_gtin.values() if len(v) > 1),
        "cross_dataset_vs_hf_legal_metrology": cross_hf,
        "off_ecosystem_independence_note": (
            "PackSense India, Open Food Facts images, OFF nutrition-table-detection, and Keetly "
            "OFF rows share the openfoodfacts_ecosystem group and are NOT independent datasets."
        ),
    }


def preannotate_image(
    image_path: Path,
    image_id: str,
    *,
    max_ocr_side: int | None = 1600,
) -> dict[str, Any]:
    """Run existing Tesseract OCR adapter and mark output PENDING_HUMAN_VERIFICATION."""
    raw = image_path.read_bytes()
    if max_ocr_side and max_ocr_side > 0:
        with Image.open(io.BytesIO(raw)) as im:
            if max(im.size) > max_ocr_side:
                rgb = im.convert("RGB")
                rgb.thumbnail((max_ocr_side, max_ocr_side), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                rgb.save(buf, format="JPEG", quality=92)
                raw = buf.getvalue()
    display_png, prep_meta = prepare(raw, image_path.name)
    started = time.perf_counter()
    ocr = recognize(display_png, image_id, prep_meta)
    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
    full_text = "\n".join(line.get("text", "") for line in ocr.get("lines", []))
    fields = extract_fields([ocr])
    return {
        "image_id": image_id,
        "engine": ocr.get("engine", "tesseract"),
        "engine_version": ocr.get("version", ""),
        "latency_ms": latency_ms,
        "script": detect_script(full_text),
        "line_count": len(ocr.get("lines", [])),
        "text_preview": full_text[:500],
        "raw_text": full_text,
        "lines": [
            {
                "id": ln.get("id"),
                "text": ln.get("text", ""),
                "confidence": ln.get("confidence"),
                "bbox": ln.get("bbox"),
            }
            for ln in ocr.get("lines", [])
        ],
        "extracted_fields": fields,
        "decoded_codes": ocr.get("codes", []),
        "quality": ocr.get("quality", {}),
        "verification_status": "PENDING_HUMAN_VERIFICATION",
        "approved_as_ground_truth": False,
        "disagreement_priority": "normal",
    }


def compare_preannotations(primary: dict[str, Any], secondary: dict[str, Any]) -> dict[str, Any]:
    """Flag field disagreements between two OCR engine pre-annotations for human review."""
    def _vals(ann: dict[str, Any]) -> dict[str, set[str]]:
        out: dict[str, set[str]] = defaultdict(set)
        for f in ann.get("extracted_fields", []):
            key = f.get("key", "")
            val = str(f.get("value") or f.get("raw") or "").strip().casefold()
            if key and val:
                out[key].add(val)
        return out

    p_map, s_map = _vals(primary), _vals(secondary)
    disagreements = []
    for key in sorted(set(p_map) | set(s_map)):
        if p_map.get(key) != s_map.get(key):
            disagreements.append(
                {
                    "field": key,
                    "primary": sorted(p_map.get(key, set())),
                    "secondary": sorted(s_map.get(key, set())),
                }
            )
    return {
        "image_id": primary["image_id"],
        "engines": [primary.get("engine"), secondary.get("engine")],
        "has_disagreement": bool(disagreements),
        "disagreements": disagreements,
        "priority": "high" if disagreements else "normal",
    }


EVIDENCE_STATES: tuple[str, ...] = (
    "DETECTED",
    "OCR_NOT_DETECTED",
    "UNREADABLE",
    "NOT_PHOTOGRAPHED",
    "CONFIRMED_MISSING",
    "NOT_APPLICABLE",
    "CONTEXT_REQUIRED",
    "CONFLICTING",
)

ORIGIN_CONTEXTS: tuple[str, ...] = (
    "DOMESTIC_CONFIRMED",
    "IMPORTED_CONFIRMED",
    "UNKNOWN",
    "CONFLICTING",
)

_DOMESTIC_ORIGIN_RE = re.compile(
    r"\b(?:made\s+in\s+india|product\s+of\s+india|country\s+of\s+origin\s*[:\-]?\s*india)\b",
    re.IGNORECASE,
)
_IMPORTED_ORIGIN_RE = re.compile(
    r"\b(?:imported\s+by|importer\s*[:\-]|made\s+in\s+(?!india\b)[a-z][a-z\s]{2,20}|product\s+of\s+(?!india\b)[a-z][a-z\s]{2,20})\b",
    re.IGNORECASE,
)


def barcode_registration_info(barcode: str | None) -> dict[str, str]:
    """Return GS1 prefix registration info strictly separate from country-of-origin proof."""
    code = normalize_barcode(barcode)
    if code.startswith("890"):
        return {
            "prefix": "890",
            "gs1_member_org": "GS1_INDIA",
            "is_country_of_origin_proof": "false",
        }
    return {
        "prefix": code[:3] if len(code) >= 3 else "",
        "gs1_member_org": "OTHER_OR_UNKNOWN",
        "is_country_of_origin_proof": "false",
    }


def resolve_origin_context(
    prod: dict[str, Any],
    *,
    ocr_text: str = "",
    has_importer_field: bool = False,
    human_origin_review: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Determine explicit country-of-origin context without inferring from GS1 barcode prefix.

    A barcode starting with `890` only indicates GS1 India membership and MUST NOT be treated
    as proof of domestic manufacture.
    """
    barcode_reg = barcode_registration_info(prod.get("code"))
    if human_origin_review and human_origin_review.get("origin_context") in ORIGIN_CONTEXTS:
        ctx = str(human_origin_review["origin_context"])
        return {
            "origin_context": ctx,
            "source": "human_verified",
            "verified": True,
            "barcode_registration": barcode_reg,
            "signals": list(human_origin_review.get("signals") or []),
        }

    # Unverified OCR/text cues only flag potential conflicts or candidates; never fabricate
    # confirmed origin from barcode prefix or unverified community metadata.
    domestic_hit = bool(_DOMESTIC_ORIGIN_RE.search(ocr_text or ""))
    imported_hit = bool(has_importer_field or _IMPORTED_ORIGIN_RE.search(ocr_text or ""))
    signals: list[str] = []
    if domestic_hit:
        signals.append("ocr_domestic_text")
    if imported_hit:
        signals.append("ocr_imported_or_foreign_origin_text")

    if domestic_hit and imported_hit:
        ctx = "CONFLICTING"
    elif domestic_hit or imported_hit:
        # Unverified OCR cue alone is insufficient to assert DOMESTIC_CONFIRMED / IMPORTED_CONFIRMED.
        ctx = "UNKNOWN"
    else:
        ctx = "UNKNOWN"

    return {
        "origin_context": ctx,
        "source": "unverified_ocr_cues" if signals else "none",
        "verified": False,
        "barcode_registration": barcode_reg,
        "signals": signals,
    }


def compute_field_coverage(
    products_acquired: list[dict[str, Any]],
    preannotations_by_id: dict[str, dict[str, Any]],
    *,
    human_reviews: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute 17-field evidence matrix using 8 explicit states and explicit origin context.

    Evidence states:
    - DETECTED: detected by OCR/barcode decoding or verified human review on a panel
    - OCR_NOT_DETECTED: suitable panel(s) present, OCR returned no hit (NOT confirmed missing)
    - UNREADABLE: panel(s) present but flagged severe quality issue and no OCR hit
    - NOT_PHOTOGRAPHED: required panel role is missing from the downloaded image set
    - CONFIRMED_MISSING: ONLY set via explicit human review with complete relevant coverage
    - NOT_APPLICABLE: ONLY set when confirmed inapplicable (e.g. importer + DOMESTIC_CONFIRMED)
    - CONTEXT_REQUIRED: applicability cannot be resolved (e.g. importer + UNKNOWN origin)
    - CONFLICTING: conflicting OCR values across panels or conflicting origin signals
    """
    counts: dict[str, Counter[str]] = {k: Counter() for k in FIELD_COVERAGE_KEYS}
    origin_counts: Counter[str] = Counter()
    off_meta_presence: Counter[str] = Counter()
    per_product: list[dict[str, Any]] = []
    reviews = human_reviews or {}

    for bundle in products_acquired:
        prod = bundle["product"]
        code = prod["code"]
        images = bundle["images"]
        if not images:
            continue
        panels = {img["panel"] for img in images}
        any_suitable = any(img.get("usable") for img in images)
        found_keys: set[str] = set()
        value_sets: dict[str, set[str]] = defaultdict(set)
        raw_texts: list[str] = []
        has_decoded_barcode = False
        extracted_all: list[dict[str, Any]] = []

        for img in images:
            ann = preannotations_by_id.get(img["image_id"])
            if not ann:
                continue
            raw_texts.append(ann.get("raw_text", ""))
            for f in ann.get("extracted_fields", []):
                extracted_all.append(f)
                mapped = _OCR_TO_COVERAGE_MAP.get(str(f.get("key", "")).lower())
                val = str(f.get("value") or f.get("raw") or "").strip()
                if mapped and val:
                    found_keys.add(mapped)
                    value_sets[mapped].add(val.casefold())
            if ann.get("decoded_codes"):
                has_decoded_barcode = True

        joined = "\n".join(raw_texts)
        if _INGREDIENTS_RE.search(joined):
            found_keys.add("ingredients")
        if _NUTRITION_RE.search(joined):
            found_keys.add("nutrition_information")
        if _FSSAI_RE.search(joined):
            found_keys.add("fssai_license")
        if _ORIGIN_RE.search(joined):
            found_keys.add("country_of_origin")
        if has_decoded_barcode:
            found_keys.add("barcode")

        # Separate record of OFF community metadata presence (NOT visual evidence!).
        if prod.get("product_name"):
            off_meta_presence["product_name"] += 1
        if prod.get("quantity_amount"):
            off_meta_presence["net_quantity"] += 1
        if code:
            off_meta_presence["barcode"] += 1

        prod_review = reviews.get(code) or {}
        origin_info = resolve_origin_context(
            prod,
            ocr_text=joined,
            has_importer_field="importer" in found_keys,
            human_origin_review=prod_review.get("origin_review"),
        )
        origin_ctx = origin_info["origin_context"]
        origin_counts[origin_ctx] += 1

        confirmed_missing_fields = {
            k
            for k, meta in (prod_review.get("field_reviews") or {}).items()
            if isinstance(meta, dict)
            and meta.get("confirmed_missing") is True
            and meta.get("complete_panel_coverage") is True
            and meta.get("verified_by_human") is True
        }

        row_status: dict[str, str] = {}
        has_back = "Back" in panels or len(images) >= 2
        has_front = "Front" in panels or len(images) >= 1
        for field in FIELD_COVERAGE_KEYS:
            if field == "importer":
                if origin_ctx == "CONFLICTING":
                    st = "CONFLICTING"
                elif origin_ctx == "DOMESTIC_CONFIRMED":
                    st = "NOT_APPLICABLE"
                elif origin_ctx == "UNKNOWN":
                    st = "DETECTED" if field in found_keys else "CONTEXT_REQUIRED"
                elif field in found_keys:
                    st = "CONFLICTING" if len(value_sets.get(field, set())) > 1 else "DETECTED"
                elif field in confirmed_missing_fields:
                    st = "CONFIRMED_MISSING"
                elif not any_suitable:
                    st = "UNREADABLE"
                elif not has_back:
                    st = "NOT_PHOTOGRAPHED"
                else:
                    st = "OCR_NOT_DETECTED"
            elif field == "country_of_origin" and origin_ctx == "CONFLICTING":
                st = "CONFLICTING"
            elif field in found_keys:
                st = "CONFLICTING" if len(value_sets.get(field, set())) > 1 else "DETECTED"
            elif field in confirmed_missing_fields:
                st = "CONFIRMED_MISSING"
            elif not any_suitable:
                st = "UNREADABLE"
            elif field == "product_name" and not has_front:
                st = "NOT_PHOTOGRAPHED"
            elif field != "product_name" and not has_back:
                st = "NOT_PHOTOGRAPHED"
            else:
                st = "OCR_NOT_DETECTED"
            row_status[field] = st
            counts[field][st] += 1
        per_product.append(
            {
                "barcode": code,
                "barcode_registration": origin_info["barcode_registration"],
                "origin_context": origin_ctx,
                "origin_evidence": origin_info,
                "panels": sorted(panels),
                "fields": row_status,
            }
        )

    total_products = len(per_product)
    return {
        "evaluated_products": total_products,
        "evidence_states": list(EVIDENCE_STATES),
        "origin_context_counts": dict(origin_counts),
        "matrix": {field: dict(counts[field]) for field in FIELD_COVERAGE_KEYS},
        "off_community_metadata_only": dict(off_meta_presence),
        "products": per_product,
        "note": (
            "GS1 barcode prefix 890 indicates registration only and is NEVER treated as proof of "
            "domestic manufacture. OCR_NOT_DETECTED is NOT a confirmed missing declaration; "
            "CONFIRMED_MISSING requires explicit human verification with complete panel coverage. "
            "OFF community metadata is counted separately and NEVER treated as visible OCR evidence."
        ),
    }


def build_evaluation_manifest(
    images: list[dict[str, Any]],
    *,
    seed: int = 42,
    dev_ratio: float = 0.40,
    cal_ratio: float = 0.20,
    near_dup_distance: int = 6,
) -> dict[str, Any]:
    """Create a product-grouped, leak-free dev/calibration/test evaluation manifest."""
    if not images:
        return {"total_images": 0, "total_clusters": 0, "splits": {}, "leak_free": True, "entries": []}

    uf = _UnionFind()
    for rec in images:
        uf.find(rec["image_id"])

    by_sha: dict[str, list[str]] = defaultdict(list)
    by_gtin: dict[str, list[str]] = defaultdict(list)
    for rec in images:
        by_sha[rec["sha256"]].append(rec["image_id"])
        g = canonical_gtin(rec.get("barcode"))
        if g:
            by_gtin[g].append(rec["image_id"])
    for group in (*by_sha.values(), *by_gtin.values()):
        for other in group[1:]:
            uf.union(group[0], other)

    for i in range(len(images)):
        for j in range(i + 1, len(images)):
            if hamming_distance(images[i]["dhash"], images[j]["dhash"]) <= near_dup_distance:
                uf.union(images[i]["image_id"], images[j]["image_id"])

    clusters: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in images:
        clusters[uf.find(rec["image_id"])].append(rec)

    ordered = sorted(clusters.items(), key=lambda kv: kv[0])
    rng = random.Random(seed)
    rng.shuffle(ordered)

    n = len(ordered)
    n_dev = max(1, round(n * dev_ratio))
    n_cal = max(1, round(n * cal_ratio)) if n >= 3 else 0
    if n_dev + n_cal >= n and n >= 3:
        n_cal = max(1, n - n_dev - 1)

    split_map: dict[str, str] = {}
    for idx, (ckey, _) in enumerate(ordered):
        if idx < n_dev:
            split_map[ckey] = "dev"
        elif idx < n_dev + n_cal:
            split_map[ckey] = "calibration"
        else:
            split_map[ckey] = "test"

    entries = []
    counts_img: Counter[str] = Counter()
    counts_prod: dict[str, set[str]] = defaultdict(set)
    for rec in images:
        cid = uf.find(rec["image_id"])
        sp = split_map[cid]
        counts_img[sp] += 1
        gtin = canonical_gtin(rec.get("barcode")) or rec["image_id"]
        counts_prod[sp].add(gtin)
        entries.append(
            {
                "image_id": rec["image_id"],
                "barcode": rec.get("barcode"),
                "canonical_gtin": gtin,
                "cluster_id": f"cl-{hashlib.sha256(cid.encode()).hexdigest()[:10]}",
                "independence_group": rec.get("independence_group", "openfoodfacts_ecosystem"),
                "split": sp,
                "frozen": sp == "test",
                "exclude_from_tuning": sp == "test",
                "modality": "public_web_images",
                "separate_from_smartphone_validation": True,
                "verification_status": "PENDING_HUMAN_VERIFICATION",
                "sha256": rec["sha256"],
                "dhash": rec["dhash"],
                "local_path": rec.get("local_path"),
            }
        )

    # Verify zero leakage across splits.
    def _overlaps(key_fn) -> int:
        seen: dict[str, set[str]] = defaultdict(set)
        for e in entries:
            k = key_fn(e)
            if k:
                seen[k].add(e["split"])
        return sum(1 for v in seen.values() if len(v) > 1)

    near_cross = 0
    for i in range(len(entries)):
        for j in range(i + 1, len(entries)):
            if entries[i]["split"] != entries[j]["split"]:
                if hamming_distance(entries[i]["dhash"], entries[j]["dhash"]) <= near_dup_distance:
                    near_cross += 1

    leaks = {
        "canonical_gtin_cross_split": _overlaps(lambda e: e["canonical_gtin"]),
        "sha256_cross_split": _overlaps(lambda e: e["sha256"]),
        "near_dup_le6_cross_split": near_cross,
    }
    return {
        "manifest_version": "1.0",
        "generated_at": datetime.now(UTC).isoformat(),
        "seed": seed,
        "modality": "public_web_images",
        "separate_from_smartphone_validation": True,
        "independence_group": "openfoodfacts_ecosystem",
        "total_images": len(entries),
        "total_clusters": len(clusters),
        "splits": {
            sp: {"images": counts_img[sp], "products": len(counts_prod[sp]), "frozen": sp == "test"}
            for sp in sorted(counts_img)
        },
        "leaks": leaks,
        "leak_free": all(v == 0 for v in leaks.values()),
        "entries": entries,
    }


def run_acquisition(
    *,
    out_dir: Path = DEFAULT_OUT_DIR,
    max_products: int = 50,
    max_images_per_product: int = 3,
    target_usable_images: int = 150,
    max_total_bytes: int = 400 * 1024 * 1024,
    preannotate_limit: int = 160,
    max_ocr_side: int = 1600,
    workers: int = 4,
    fetch_product_json: bool = True,
    hf_split_manifest: Path | None = REPO_ROOT / ".local" / "hf_legal_metrology" / "_cleaned_split_v1.json",
) -> dict[str, Any]:
    """Execute bounded end-to-end PackSense -> Open Food Facts S3 acquisition pilot."""
    out_dir.mkdir(parents=True, exist_ok=True)
    fetcher = ResumableFetcher(min_interval_s=0.12, max_total_bytes=max_total_bytes)

    ps = PackSenseAdapter(out_dir, fetcher)
    catalogue_info = ps.fetch_catalogue()
    candidates, cat_summary = ps.select_indian_candidates(
        Path(catalogue_info["path"]),
        limit=max_products,
        require_gs1_890=True,
    )

    off = OpenFoodFactsS3Adapter(out_dir, fetcher, fetch_product_json=fetch_product_json)
    bundles: list[dict[str, Any]] = []
    all_images: list[dict[str, Any]] = []
    storage_capped = False

    for cand in candidates:
        try:
            bundle = off.acquire_product(cand, max_images_per_product=max_images_per_product)
            bundles.append(bundle)
            all_images.extend(bundle["images"])
        except StorageLimitExceededError as exc:
            storage_capped = True
            fetcher._record_failure("storage_cap", str(exc))
            break

    usable_images = [img for img in all_images if img["usable"]]
    unusable_images = [img for img in all_images if not img["usable"]]

    # Quality issue breakdown.
    issue_counts: Counter[str] = Counter()
    panel_counts: Counter[str] = Counter()
    for img in all_images:
        panel_counts[img["panel"]] += 1
        for iss in img["quality"].get("issues") or []:
            issue_counts[iss] += 1

    overlaps = analyze_cross_dataset_overlaps(all_images, hf_split_manifest=hf_split_manifest)

    # Pre-annotate usable images (bounded, parallel across subprocess Tesseract calls, resumable cache).
    cache_jsonl = out_dir / "_preannotations_cache.jsonl"
    preannotations: dict[str, dict[str, Any]] = {}
    if cache_jsonl.exists():
        for line in cache_jsonl.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
                if isinstance(rec, dict) and rec.get("image_id"):
                    preannotations[rec["image_id"]] = rec
            except json.JSONDecodeError:
                continue

    script_counts: Counter[str] = Counter()
    latencies: list[float] = []
    targets = usable_images[:preannotate_limit]
    pending = [img for img in targets if img["image_id"] not in preannotations]
    print(
        f"[open_acquisition] products={len(bundles)} images={len(all_images)} usable={len(usable_images)} "
        f"preannotate_targets={len(targets)} cached={len(targets)-len(pending)} pending={len(pending)} workers={workers}",
        flush=True,
    )
    prev_engine = os.environ.get("OCR_ENGINE")
    os.environ["OCR_ENGINE"] = "tesseract"
    try:
        if pending:
            with cache_jsonl.open("a", encoding="utf-8") as cache_fh, ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
                future_map = {
                    pool.submit(
                        preannotate_image,
                        REPO_ROOT / img["local_path"],
                        img["image_id"],
                        max_ocr_side=max_ocr_side,
                    ): img
                    for img in pending
                }
                done_count = 0
                for fut in as_completed(future_map):
                    img = future_map[fut]
                    done_count += 1
                    try:
                        ann = fut.result()
                    except (ValueError, RuntimeError, OSError) as exc:
                        fetcher._record_failure(str(img["local_path"]), f"ocr_failed: {type(exc).__name__}: {exc}")
                        continue
                    preannotations[img["image_id"]] = ann
                    cache_fh.write(json.dumps(ann, ensure_ascii=False) + "\n")
                    cache_fh.flush()
                    if done_count % 10 == 0 or done_count == len(pending):
                        print(f"[open_acquisition] ocr {done_count}/{len(pending)} done (latest={ann['latency_ms']:.0f}ms)", flush=True)
        for img in targets:
            ann = preannotations.get(img["image_id"])
            if ann:
                script_counts[ann["script"]] += 1
                latencies.append(ann["latency_ms"])
    finally:
        if prev_engine is None:
            os.environ.pop("OCR_ENGINE", None)
        else:
            os.environ["OCR_ENGINE"] = prev_engine

    coverage = compute_field_coverage(bundles, preannotations)
    eval_manifest = build_evaluation_manifest(usable_images)

    report = {
        "pipeline_version": "6.2.0",
        "generated_at": datetime.now(UTC).isoformat(),
        "catalogue": {**catalogue_info, **cat_summary},
        "acquisition_params": {
            "max_products": max_products,
            "max_images_per_product": max_images_per_product,
            "target_usable_images": target_usable_images,
            "max_total_bytes": max_total_bytes,
            "preannotate_limit": preannotate_limit,
            "max_ocr_side": max_ocr_side,
            "workers": workers,
        },
        "totals": {
            "candidate_products_checked": len(bundles),
            "products_with_images": sum(1 for b in bundles if b["images"]),
            "images_downloaded": len(all_images),
            "usable_images": len(usable_images),
            "unusable_images": len(unusable_images),
            "rejected_downloads": sum(len(b["rejected"]) for b in bundles),
            "total_bytes_downloaded_this_run": fetcher.bytes_downloaded,
            "http_requests": fetcher.request_count,
            "cache_hits": fetcher.cache_hits,
            "storage_capped": storage_capped,
            "failures": len(fetcher.failures),
        },
        "panel_distribution": dict(panel_counts),
        "quality_issues": dict(issue_counts),
        "script_distribution_preannotated": dict(script_counts),
        "preannotation_summary": {
            "images_preannotated": len(preannotations),
            "engine": "tesseract",
            "max_ocr_side": max_ocr_side,
            "verification_status": "PENDING_HUMAN_VERIFICATION",
            "approved_as_ground_truth": 0,
            "mean_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else 0.0,
        },
        "cross_dataset_overlaps": overlaps,
        "field_coverage": coverage,
        "evaluation_manifest_summary": {k: v for k, v in eval_manifest.items() if k != "entries"},
        "attribution": [
            SOURCE_REGISTRY["packsense_india"]["attribution"],
            SOURCE_REGISTRY["openfoodfacts_images"]["attribution"],
        ],
        "failures": fetcher.failures[:50],
    }

    (out_dir / "_acquisition_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (out_dir / "_eval_manifest_v1.json").write_text(json.dumps(eval_manifest, indent=2), encoding="utf-8")
    (out_dir / "_preannotations_pending_review.json").write_text(
        json.dumps(list(preannotations.values()), indent=2), encoding="utf-8"
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LabelSure Phase 6.2 Open Dataset Acquisition")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--max-products", type=int, default=50)
    parser.add_argument("--max-images-per-product", type=int, default=3)
    parser.add_argument("--max-total-mb", type=int, default=400)
    parser.add_argument("--preannotate-limit", type=int, default=160)
    parser.add_argument("--max-ocr-side", type=int, default=1600)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--no-product-json", action="store_true")
    args = parser.parse_args(argv)

    report = run_acquisition(
        out_dir=args.out_dir,
        max_products=args.max_products,
        max_images_per_product=args.max_images_per_product,
        max_total_bytes=args.max_total_mb * 1024 * 1024,
        preannotate_limit=args.preannotate_limit,
        max_ocr_side=args.max_ocr_side,
        workers=args.workers,
        fetch_product_json=not args.no_product_json,
    )
    print(json.dumps(
        {
            "totals": report["totals"],
            "panel_distribution": report["panel_distribution"],
            "quality_issues": report["quality_issues"],
            "script_distribution_preannotated": report["script_distribution_preannotated"],
            "preannotation_summary": report["preannotation_summary"],
            "evaluation_manifest_summary": report["evaluation_manifest_summary"],
        },
        indent=2,
    ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
