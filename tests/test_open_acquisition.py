"""Unit tests for Phase 6.2 open dataset acquisition safeguards and evaluation manifests."""

from __future__ import annotations

import hashlib
import io
import json
import urllib.error
from email.message import Message
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from benchmarks.open_acquisition import (
    ChecksumMismatchError,
    LicenseRejectedError,
    PackSenseAdapter,
    ResumableFetcher,
    StorageLimitExceededError,
    analyze_cross_dataset_overlaps,
    build_evaluation_manifest,
    canonical_gtin,
    check_license_allowed,
    compare_preannotations,
    compute_field_coverage,
    detect_script,
    infer_panel_type,
    off_barcode_prefix,
    parse_s3_list_xml,
    select_off_image_keys,
    validate_image_bytes,
)


def _make_jpeg(color: tuple[int, int, int] = (240, 240, 240), text: str = "MRP Rs 50") -> bytes:
    im = Image.new("RGB", (600, 400), color)
    draw = ImageDraw.Draw(im)
    for y in range(40, 360, 40):
        draw.text((30, y), f"{text} line {y}", fill=(20, 20, 20))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


class _FakeResp:
    def __init__(self, data: bytes, status: int = 200) -> None:
        self._buf = io.BytesIO(data)
        self.status = status

    def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)

    def __enter__(self) -> _FakeResp:
        return self

    def __exit__(self, *args) -> None:
        return None


def test_license_gate_allows_open_and_rejects_unresolved() -> None:
    assert check_license_allowed("packsense_india")["data_license"] == "ODbL-1.0"
    assert check_license_allowed("openfoodfacts_images")["image_license"] == "CC-BY-SA-3.0"
    assert check_license_allowed("keetly_core_65")["image_license"] == "CC0-1.0"
    assert check_license_allowed("expdate_kist")["image_license"] == "CC-BY-4.0"

    with pytest.raises(LicenseRejectedError):
        check_license_allowed("hf_legal_metrology")
    # audit_only permits metadata inspection without downloading images.
    assert check_license_allowed("hf_legal_metrology", audit_only=True)["image_license"] == "UNRESOLVED_IMAGE_RIGHTS"

    with pytest.raises(LicenseRejectedError):
        check_license_allowed("nonexistent_source")


def test_off_barcode_prefix_and_canonical_gtin() -> None:
    assert off_barcode_prefix("8900000002078") == "data/890/000/000/2078/"
    assert off_barcode_prefix("12345678") == "data/12345678/"
    assert canonical_gtin("00890123456789") == "890123456789"
    with pytest.raises(ValueError):
        off_barcode_prefix("abc")


def test_s3_listing_prefers_full_and_skips_small_thumbnails() -> None:
    xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">
      <Contents><Key>data/890/000/000/2078/1.100.jpg</Key><Size>3000</Size></Contents>
      <Contents><Key>data/890/000/000/2078/1.200.jpg</Key><Size>7000</Size></Contents>
      <Contents><Key>data/890/000/000/2078/1.400.jpg</Key><Size>19000</Size></Contents>
      <Contents><Key>data/890/000/000/2078/1.jpg</Key><Size>174000</Size></Contents>
      <Contents><Key>data/890/000/000/2078/2.400.jpg</Key><Size>22000</Size></Contents>
      <Contents><Key>data/890/000/000/2078/3.jpg</Key><Size>9000000</Size></Contents>
    </ListBucketResult>"""
    parsed = parse_s3_list_xml(xml)
    chosen = select_off_image_keys(parsed, max_images=4, max_file_bytes=4 * 1024 * 1024)
    assert [(c["image_num"], c["variant"]) for c in chosen] == [("1", "full"), ("2", "400")]


def test_resumable_download_cache_and_checksum(tmp_path: Path) -> None:
    payload = b"hello world packsense sample bytes"
    sha = hashlib.sha256(payload).hexdigest()
    calls: list[str | None] = []

    def opener(req, timeout=10):
        rng = req.get_header("Range")
        calls.append(rng)
        if rng == "bytes=12-":
            return _FakeResp(payload[12:], status=206)
        return _FakeResp(payload, status=200)

    fetcher = ResumableFetcher(min_interval_s=0.0, opener=opener, sleep_fn=lambda _: None)
    dest = tmp_path / "sample.bin"
    part = dest.with_suffix(".bin.part")
    part.write_bytes(payload[:12])

    res = fetcher.download_to_file("https://example.test/sample.bin", dest, expected_sha256=sha)
    assert res["resumed"] is True
    assert res["sha256"] == sha
    assert dest.read_bytes() == payload
    assert calls == ["bytes=12-"]

    # Second call uses cache without hitting opener again.
    res2 = fetcher.download_to_file("https://example.test/sample.bin", dest, expected_sha256=sha)
    assert res2["cached"] is True
    assert len(calls) == 1

    # Checksum mismatch removes .part and logs failure.
    bad_dest = tmp_path / "bad.bin"
    with pytest.raises(ChecksumMismatchError):
        fetcher.download_to_file("https://example.test/bad.bin", bad_dest, expected_sha256="0" * 64)
    assert not bad_dest.exists()
    assert not bad_dest.with_suffix(".bin.part").exists()
    assert fetcher.failures


def test_rate_limiting_backoff_and_storage_cap(tmp_path: Path) -> None:
    sleeps: list[float] = []
    attempts = {"n": 0}

    def flaky_opener(req, timeout=10):
        attempts["n"] += 1
        if attempts["n"] == 1:
            hdrs = Message()
            hdrs["Retry-After"] = "2"
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", hdrs, None)
        if attempts["n"] == 2:
            raise urllib.error.HTTPError(req.full_url, 503, "Unavailable", Message(), None)
        return _FakeResp(b"ok-bytes", status=200)

    fetcher = ResumableFetcher(min_interval_s=0.0, max_retries=3, opener=flaky_opener, sleep_fn=sleeps.append)
    st, data = fetcher.fetch_bytes("https://example.test/item")
    assert st == 200 and data == b"ok-bytes"
    assert attempts["n"] == 3
    assert sleeps[0] == 2.0
    assert sleeps[1] == 1.0  # exponential backoff 0.5 * 2^1

    # Storage cap stops oversized download.
    capped = ResumableFetcher(
        min_interval_s=0.0,
        max_total_bytes=5,
        opener=lambda req, timeout=10: _FakeResp(b"1234567890", status=200),
        sleep_fn=lambda _: None,
    )
    with pytest.raises(StorageLimitExceededError):
        capped.download_to_file("https://example.test/big", tmp_path / "big.bin")


def test_range_416_recovery(tmp_path: Path) -> None:
    payload = b"fresh-full-file"
    seen = {"n": 0}

    def opener(req, timeout=10):
        seen["n"] += 1
        if seen["n"] == 1:
            raise urllib.error.HTTPError(req.full_url, 416, "Range Not Satisfiable", Message(), None)
        return _FakeResp(payload, status=200)

    dest = tmp_path / "recover.bin"
    dest.with_suffix(".bin.part").write_bytes(b"stale-longer-partial-data")
    fetcher = ResumableFetcher(min_interval_s=0.0, opener=opener, sleep_fn=lambda _: None)
    res = fetcher.download_to_file("https://example.test/recover", dest)
    assert res["bytes"] == len(payload)
    assert dest.read_bytes() == payload


def test_validate_image_bytes_and_packsense_filtering(tmp_path: Path) -> None:
    good = _make_jpeg()
    ok = validate_image_bytes(good)
    assert ok["valid"] is True
    assert ok["quality"]["width"] == 600
    assert len(ok["dhash"]) == 16
    assert validate_image_bytes(b"not-an-image")["valid"] is False
    assert validate_image_bytes(b"")["valid"] is False

    csv_path = tmp_path / "india_products.csv"
    csv_path.write_text(
        "code,product_name,brands,quantity_amount,quantity_unit,categories_tags,labels_tags,allergens_tags,existence_status\n"
        "3017620422003,Global Spread,BrandX,400,g,en:spreads,,,confirmed_exists\n"
        "8901058851234,Masala Noodles,BrandA,280,g,en:noodles,en:veg,en:gluten,confirmed_exists\n"
        "008901058851234,Masala Noodles Dup,BrandA,280,g,,,,confirmed_exists\n"
        "8901058859999,,BrandB,100,g,,,,present_in_snapshot\n"
        "8901058852222,Spiced Biscuits,BrandC,150,g,,,,present_in_snapshot\n",
        encoding="utf-8",
    )
    # Leading-zero duplicate has different canonical check only when prefix matches; exact 890* checked:
    selected, summary = PackSenseAdapter.select_indian_candidates(csv_path, limit=10, require_gs1_890=True)
    assert [r["code"] for r in selected] == ["8901058851234", "8901058852222"]
    assert summary["total_csv_rows"] == 5
    assert summary["eligible_indian_candidates"] == 2


def test_panel_inference_script_detection_and_cross_dataset_overlaps(tmp_path: Path) -> None:
    sel = {"front": {"display": {"en": "https://images.openfoodfacts.org/images/products/1/front_en.3.400.jpg"}}}
    assert infer_panel_type("1", sel) == "Unknown"
    assert infer_panel_type("front_en", sel) == "Unknown"
    prod_imgs = {"front_en": {"imgid": "1", "rev": "3"}, "nutrition_en": {"imgid": "4", "rev": "2"}}
    assert infer_panel_type("1", sel, prod_imgs) == "Front"
    assert infer_panel_type("4", sel, prod_imgs) == "Back"
    sel2 = {"ingredients": {"display": {"en": "https://images.openfoodfacts.org/images/products/1/2.400.jpg"}}}
    assert infer_panel_type("2", sel2) == "Back"
    assert detect_script("MRP ₹40 वजन 100 g") == "mixed"
    assert detect_script("सामग्री") == "hi"
    assert detect_script("Net Qty 100 g") == "en"

    hf_manifest = tmp_path / "hf_split.json"
    hf_manifest.write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "image_path": "images/train/a.jpg",
                        "sha256": "aaa",
                        "dhash": "0000000000000000",
                        "ean": "8901111111111",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    imgs = [
        {"image_id": "off-1", "barcode": "8901111111111", "sha256": "aaa", "dhash": "0000000000000001"},
        {"image_id": "off-2", "barcode": "8902222222222", "sha256": "bbb", "dhash": "0000000000000003"},
        {"image_id": "off-3", "barcode": "8902222222222", "sha256": "bbb", "dhash": "0000000000000003"},
    ]
    ov = analyze_cross_dataset_overlaps(imgs, hf_split_manifest=hf_manifest)
    assert ov["within_exact_duplicate_groups"] == [["off-2", "off-3"]]
    assert len(ov["cross_dataset_vs_hf_legal_metrology"]["exact_sha256_overlaps"]) == 1
    assert len(ov["cross_dataset_vs_hf_legal_metrology"]["canonical_gtin_overlaps"]) == 1
    assert len(ov["cross_dataset_vs_hf_legal_metrology"]["near_dup_le6_pairs"]) == 2


def test_field_coverage_disagreement_and_leak_free_manifest() -> None:
    bundles = [
        {
            "product": {"code": "8901000000001", "product_name": "Demo Tea", "quantity_amount": "250"},
            "images": [
                {"image_id": "i1", "panel": "Front", "usable": True},
            ],
        },
        {
            "product": {"code": "8901000000002", "product_name": "Demo Chips", "quantity_amount": "100"},
            "images": [
                {"image_id": "i2", "panel": "Front", "usable": False},
                {"image_id": "i3", "panel": "Back", "usable": False},
            ],
        },
    ]
    preanns = {
        "i1": {
            "image_id": "i1",
            "raw_text": "Ingredients: Tea leaves. FSSAI 10012022000123",
            "extracted_fields": [{"key": "mrp", "value": "50"}],
            "decoded_codes": [],
        }
    }
    cov = compute_field_coverage(bundles, preanns)
    by_code = {p["barcode"]: p["fields"] for p in cov["products"]}
    by_prod = {p["barcode"]: p for p in cov["products"]}
    assert by_code["8901000000001"]["mrp"] == "DETECTED"
    assert by_code["8901000000001"]["fssai_license"] == "DETECTED"
    assert by_code["8901000000001"]["ingredients"] == "DETECTED"
    # Net qty is in OFF metadata only — MUST NOT be counted as DETECTED!
    assert by_code["8901000000001"]["net_quantity"] == "NOT_PHOTOGRAPHED"
    assert cov["off_community_metadata_only"]["net_quantity"] == 2
    assert by_code["8901000000002"]["mrp"] == "UNREADABLE"
    # GS1 890 prefix MUST NOT imply domestic manufacture or NOT_APPLICABLE importer!
    assert by_prod["8901000000001"]["origin_context"] == "UNKNOWN"
    assert by_prod["8901000000001"]["barcode_registration"]["is_country_of_origin_proof"] == "false"
    assert by_code["8901000000001"]["importer"] == "CONTEXT_REQUIRED"

    # Explicit origin contexts + CONFIRMED_MISSING gate + CONFLICTING cross-panel values.
    bundles_ext = [
        {
            "product": {"code": "8901000000010", "product_name": "Dom"},
            "images": [{"image_id": "d1", "panel": "Front", "usable": True}, {"image_id": "d2", "panel": "Back", "usable": True}],
        },
        {
            "product": {"code": "8901000000011", "product_name": "Imp"},
            "images": [{"image_id": "m1", "panel": "Front", "usable": True}, {"image_id": "m2", "panel": "Back", "usable": True}],
        },
        {
            "product": {"code": "8901000000012", "product_name": "Conf"},
            "images": [{"image_id": "c1", "panel": "Front", "usable": True}, {"image_id": "c2", "panel": "Back", "usable": True}],
        },
    ]
    pre_ext = {
        "d1": {"image_id": "d1", "raw_text": "Made in India", "extracted_fields": [{"key": "mrp", "value": "40"}], "decoded_codes": []},
        "d2": {"image_id": "d2", "raw_text": "", "extracted_fields": [{"key": "mrp", "value": "50"}], "decoded_codes": []},
        "m1": {"image_id": "m1", "raw_text": "Imported by Demo Pvt Ltd", "extracted_fields": [], "decoded_codes": []},
        "c1": {"image_id": "c1", "raw_text": "Made in India. Imported by Global Co.", "extracted_fields": [], "decoded_codes": []},
    }
    reviews_ext = {
        "8901000000010": {
            "origin_review": {"origin_context": "DOMESTIC_CONFIRMED"},
            "field_reviews": {
                "batch": {"confirmed_missing": True, "complete_panel_coverage": True, "verified_by_human": True},
                # Incomplete coverage must NOT become CONFIRMED_MISSING.
                "fssai_license": {"confirmed_missing": True, "complete_panel_coverage": False, "verified_by_human": True},
            },
        },
        "8901000000011": {"origin_review": {"origin_context": "IMPORTED_CONFIRMED"}},
    }
    cov2 = compute_field_coverage(bundles_ext, pre_ext, human_reviews=reviews_ext)
    p2 = {p["barcode"]: p for p in cov2["products"]}
    assert p2["8901000000010"]["fields"]["importer"] == "NOT_APPLICABLE"
    assert p2["8901000000010"]["fields"]["mrp"] == "CONFLICTING"
    assert p2["8901000000010"]["fields"]["batch"] == "CONFIRMED_MISSING"
    assert p2["8901000000010"]["fields"]["fssai_license"] == "OCR_NOT_DETECTED"
    assert p2["8901000000011"]["fields"]["importer"] == "OCR_NOT_DETECTED"
    assert p2["8901000000012"]["origin_context"] == "CONFLICTING"
    assert p2["8901000000012"]["fields"]["importer"] == "CONFLICTING"
    assert p2["8901000000012"]["fields"]["country_of_origin"] == "CONFLICTING"

    dis = compare_preannotations(
        {"image_id": "i1", "engine": "tesseract", "extracted_fields": [{"key": "mrp", "value": "50"}]},
        {"image_id": "i1", "engine": "paddle", "extracted_fields": [{"key": "mrp", "value": "55"}]},
    )
    assert dis["has_disagreement"] is True
    assert dis["priority"] == "high"

    # Evaluation manifest groups identical GTINs and near-dups into one split with zero leaks.
    sample_imgs = [
        {"image_id": f"p{i}-1", "barcode": f"89010000000{i:02d}", "sha256": f"s{i}a", "dhash": f"{i * 1111111111111111 % (1<<64):016x}"}
        for i in range(1, 11)
    ] + [
        {"image_id": "p1-2", "barcode": "8901000000001", "sha256": "s1b", "dhash": "ffffffffffffffff"}
    ]
    manifest = build_evaluation_manifest(sample_imgs, seed=7)
    assert manifest["leak_free"] is True
    assert manifest["leaks"]["canonical_gtin_cross_split"] == 0
    assert manifest["leaks"]["sha256_cross_split"] == 0
    assert manifest["leaks"]["near_dup_le6_cross_split"] == 0
    splits_p1 = {e["split"] for e in manifest["entries"] if e["barcode"] == "8901000000001"}
    assert len(splits_p1) == 1
    assert all(e["verification_status"] == "PENDING_HUMAN_VERIFICATION" for e in manifest["entries"])
    assert any(e["frozen"] and e["exclude_from_tuning"] for e in manifest["entries"])
