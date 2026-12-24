"""Reusable Phase 3 E2E acceptance, negative tests, restart persistence, PDF & OCR benchmark.

Run against an explicitly enabled, disposable FastAPI + PostgreSQL + MinIO demo stack:
    python tests/e2e_phase3.py

Environment variables:
    BASE_URL        Target server origin (default: http://127.0.0.1:3000)
    NOTO_FONT_DIR   Directory with NotoSans-{Regular,Bold}.ttf and NotoSansDevanagari-Regular.ttf
    E2E_OUTPUT      Optional path to write JSON results summary
    COMPOSE_PROJECT Optional Docker Compose project name passed to `-p` during restart checks

Flags:
    --skip-restart  Skip Docker Compose restart persistence checks
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pypdf import PdfReader

BASE = os.getenv("BASE_URL", "http://127.0.0.1:3000").strip() or "http://127.0.0.1:3000"
HEADERS = {"X-LabelSure": "1"}
FONT_DIR = Path(
    os.getenv("NOTO_FONT_DIR", "").strip() or "/usr/share/fonts/truetype/noto"
)
REG = str(FONT_DIR / "NotoSans-Regular.ttf")
BOLD = str(FONT_DIR / "NotoSans-Bold.ttf")
DEV = str(FONT_DIR / "NotoSansDevanagari-Regular.ttf")


def make_label(lines: list[str], title: str, bg="#ffffff", blur=0.0, fmt="PNG") -> bytes:
    """Generate a synthetic package panel image using separate Devanagari/Latin font runs."""
    w, h = 1000, max(420, 140 + 68 * len(lines))
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, w, 92), fill="#0f3d3e")
    d.text((36, 24), title, "#ffffff", ImageFont.truetype(BOLD, 38))
    y = 120
    for text in lines:
        x = 40
        for part in re.split(r"([\u0900-\u097F\u200c\u200d]+)", text):
            if not part:
                continue
            has_dev = "\u0900" <= part[0] <= "\u097F"
            font = ImageFont.truetype(DEV if has_dev else REG, 36)
            d.text((x, y), part, "#102844", font)
            x += int(d.textlength(part, font=font))
        y += 66
    if blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur))
    buf = io.BytesIO()
    img.save(buf, fmt, **({"quality": 92} if fmt == "JPEG" else {}))
    return buf.getvalue()


def wait_analysis(client: httpx.Client, aid: str, timeout_s: float = 45.0) -> dict:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        r = client.get(f"/api/analyses/{aid}")
        r.raise_for_status()
        data = r.json()
        if data["status"] in ("completed", "failed"):
            return data
        time.sleep(0.4)
    raise AssertionError(f"Analysis {aid} timed out")


def login(client: httpx.Client, role: str) -> dict:
    r = client.post("/api/demo", json={"role": role})
    r.raise_for_status()
    return r.json()


def upload_and_submit(
    client: httpx.Client,
    name: str,
    context: dict,
    panels: list[tuple[str, str, bytes, str]],
) -> tuple[dict, float]:
    a = (
        client.post("/api/analyses", json={"name": name, "context": context})
        .raise_for_status()
        .json()
    )
    aid = a["id"]
    for panel, fname, data, mime in panels:
        client.post(
            f"/api/analyses/{aid}/images",
            data={"panel": panel},
            files={"file": (fname, data, mime)},
        ).raise_for_status()
    t0 = time.monotonic()
    client.post(f"/api/analyses/{aid}/submit", json={"mode": "demo"}).raise_for_status()
    done = wait_analysis(client, aid)
    elapsed = time.monotonic() - t0
    return done, elapsed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-restart",
        action="store_true",
        help="Skip Docker Compose restart persistence checks.",
    )
    args = parser.parse_args()

    report: dict = {
        "unseen_benchmark": [],
        "negative_cases": {},
        "persistence": {},
        "pdf_check": {},
        "isolation": {},
        "concurrency": {},
    }

    # 1. Verify /health and /api/readiness (RBAC)
    with httpx.Client(base_url=BASE, headers=HEADERS, timeout=20) as c:
        h = c.get("/health").raise_for_status().json()
        print("HEALTH:", json.dumps(h))
        assert h["backend"] == "ok"
        assert h["database"] == "postgresql"
        assert h["object_storage"] == "minio"
        assert h["ocr_engine"] == "tesseract"
        assert h["pdf_generation"] == "reportlab"
        assert h["worker"] == "online"

        assert c.get("/api/readiness").status_code == 401
        login(c, "manufacturer")
        assert c.get("/api/readiness").status_code == 403
        login(c, "maintainer")
        ready = c.get("/api/readiness").raise_for_status().json()
        names = [item["name"] for item in ready["items"]]
        print("READINESS ITEMS:", [(i["name"], i["status"]) for i in ready["items"]])
        for req in (
            "Backend",
            "Database",
            "Worker",
            "OCR engine",
            "Rule library",
            "Private storage",
            "PDF generation",
        ):
            assert req in names, f"Missing readiness item {req}"

    # 2. Five distinct synthetic product labels (not part of samples/)
    unseen = [
        {
            "name": "Masala Oats Pouch (हिंदी मिश्रित)",
            "expected": {
                "product_name": "Masala Oats",
                "net_quantity": ("400", "g"),
                "mrp": ("145.00", "INR"),
                "manufacture_date": "2026-09-10",
                "use_by": "2027-09-09",
                "batch": "MO2609",
            },
            "panels": [
                (
                    "Front",
                    "oats_front.png",
                    make_label(
                        [
                            "Product: Masala Oats",
                            "शुद्ध मात्रा: 400 g",
                            "MRP: ₹ 145.00",
                            "Unit price: Rs. 0.36/g",
                        ],
                        "EVERGREEN FOODS",
                    ),
                    "image/png",
                ),
                (
                    "Back",
                    "oats_back.png",
                    make_label(
                        [
                            "Manufactured: 2026-09-10",
                            "Use by: 2027-09-09",
                            "Batch: MO2609",
                            "Country of origin: India",
                            "Manufactured by: Evergreen Mills",
                            "Consumer care: care@evergreen.invalid",
                        ],
                        "PACK DETAILS",
                    ),
                    "image/png",
                ),
            ],
            "expected_outcome": "Pass",
        },
        {
            "name": "Mango Juice Bottle",
            "expected": {
                "product_name": "Mango Juice",
                "net_quantity": ("500", "mL"),
                "mrp": ("35.00", "INR"),
                "manufacture_date": "2026-10-01",
                "use_by": "2027-04-01",
                "batch": "MJ441",
            },
            "panels": [
                (
                    "Front",
                    "juice.jpg",
                    make_label(
                        [
                            "Product: Mango Juice",
                            "Net Quantity: 500 mL",
                            "MRP: Rs. 35.00",
                            "Manufactured: 2026-10-01",
                            "Use by: 2027-04-01",
                            "Batch: MJ441",
                        ],
                        "ORCHARD SIP",
                        fmt="JPEG",
                    ),
                    "image/jpeg",
                )
            ],
            "expected_outcome": "Pass",
        },
        {
            "name": "Turmeric Spice Box",
            "expected": {
                "product_name": "Turmeric Powder",
                "net_quantity": ("200", "g"),
                "mrp": ("68.50", "INR"),
                "batch": "TP908",
            },
            "panels": [
                (
                    "Front",
                    "spice.png",
                    make_label(
                        [
                            "Product: Turmeric Powder",
                            "Net Quantity: 200 g",
                            "MRP: INR 68.50",
                            "Batch: TP908",
                            "Country of origin: India",
                        ],
                        "SUNSPICE",
                    ),
                    "image/png",
                )
            ],
            "expected_outcome": "Unverified",
        },
        {
            "name": "Zero-Quantity Defect Pack",
            "expected": {"net_quantity": ("0", "g"), "mrp": ("50.00", "INR")},
            "panels": [
                (
                    "Front",
                    "zero_unseen.png",
                    make_label(
                        [
                            "Product: Test Biscuit",
                            "Net Quantity: 0 g",
                            "MRP: ₹ 50.00",
                        ],
                        "SYNTHETIC DEFECT",
                    ),
                    "image/png",
                )
            ],
            "expected_outcome": "Fail",
        },
        {
            "name": "Assam Tea Tin (Hindi+English)",
            "expected": {
                "product_name": "Assam Tea",
                "net_quantity": ("250", "g"),
                "mrp": ("210.00", "INR"),
                "manufacture_date": "2026-06-15",
                "use_by": "2026-05-01",
            },
            "panels": [
                (
                    "Front",
                    "tea.png",
                    make_label(
                        [
                            "Product: Assam Tea",
                            "Net Quantity: 250 g",
                            "MRP: Rs. 210.00",
                            "Manufactured: 2026-06-15",
                            "Use by: 2026-05-01",
                            "मूल देश: भारत",
                        ],
                        "VALLEY LEAF",
                    ),
                    "image/png",
                )
            ],
            "expected_outcome": "Warning",
        },
    ]

    with httpx.Client(base_url=BASE, headers=HEADERS, timeout=30) as m:
        login(m, "manufacturer")
        persisted_ids = []
        total_fields = 0
        exact_hits = 0
        for case in unseen:
            done, elapsed = upload_and_submit(
                m,
                case["name"],
                {"category": "Food", "origin": "domestic"},
                case["panels"],
            )
            assert done["status"] == "completed", f"{case['name']} failed: {done}"
            persisted_ids.append(done["id"])
            snap = done["snapshot"]
            fields_by_key = {f["key"]: f for f in snap["fields"]}
            hits = 0
            misses = []
            for k, exp in case["expected"].items():
                total_fields += 1
                f = fields_by_key.get(k)
                if isinstance(exp, tuple):
                    ok = bool(f and f["value"] == exp[0] and f["unit"] == exp[1])
                else:
                    ok = bool(f and f["value"] == exp)
                if ok:
                    hits += 1
                    exact_hits += 1
                else:
                    misses.append(
                        {
                            "field": k,
                            "expected": exp,
                            "got": (f["value"], f["unit"]) if f else None,
                        }
                    )
            entry = {
                "name": case["name"],
                "analysis_id": done["id"],
                "elapsed_s": round(elapsed, 2),
                "expected_outcome": case["expected_outcome"],
                "actual_outcome": done["outcome"],
                "hits": hits,
                "total": len(case["expected"]),
                "misses": misses,
                "outcome_matched": done["outcome"] == case["expected_outcome"],
                "engines": snap["engines"],
            }
            report["unseen_benchmark"].append(entry)
            print("UNSEEN:", json.dumps(entry, ensure_ascii=False))

        # 3. ReportLab PDF parity (English + Hindi + ₹) on Masala Oats analysis
        oats_id = persisted_ids[0]
        oats_json = (
            m.get(f"/api/analyses/{oats_id}/report.json").raise_for_status().json()
        )
        pdf_res = m.get(f"/api/analyses/{oats_id}/report.pdf")
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"] == "application/pdf"
        reader = PdfReader(io.BytesIO(pdf_res.content))
        pdf_text = "\n".join(p.extract_text() or "" for p in reader.pages)
        img_count = sum(len(p.images) for p in reader.pages)
        report["pdf_check"] = {
            "bytes": len(pdf_res.content),
            "pages": len(reader.pages),
            "embedded_images": img_count,
            "has_analysis_id": oats_id in pdf_text,
            "has_product_name": "Masala Oats" in pdf_text,
            "has_rupee_symbol": "₹" in pdf_text,
            "has_demo_watermark": "DEMO RULES" in pdf_text,
            "has_disclaimer": "Preliminary screening" in pdf_text,
            "has_outcome": oats_json["outcome"] in pdf_text,
            "has_devanagari": any("\u0900" <= ch <= "\u097f" for ch in pdf_text),
            "no_internal_docker_host": "objects:9000" not in pdf_text
            and "db:5432" not in pdf_text,
        }
        print("PDF CHECK:", json.dumps(report["pdf_check"]))
        assert report["pdf_check"]["has_analysis_id"]
        assert report["pdf_check"]["has_rupee_symbol"]
        assert report["pdf_check"]["embedded_images"] > 0
        assert report["pdf_check"]["no_internal_docker_host"]

        img_id = oats_json["images"][0]["id"]
        img_res = m.get(f"/api/images/{img_id}")
        assert (
            img_res.status_code == 200
            and img_res.headers["content-type"] == "image/png"
        )
        assert img_res.content.startswith(b"\x89PNG")
        assert "objects:9000" not in json.dumps(oats_json)

        # 4. Negative scenarios
        draft = (
            m.post(
                "/api/analyses",
                json={"name": "Negative tests", "context": {"category": "Food"}},
            )
            .raise_for_status()
            .json()
        )
        did = draft["id"]
        report["negative_cases"]["empty_submit"] = m.post(
            f"/api/analyses/{did}/submit", json={"mode": "demo"}
        ).status_code
        assert report["negative_cases"]["empty_submit"] == 422
        report["negative_cases"]["corrupted_image"] = m.post(
            f"/api/analyses/{did}/images",
            files={"file": ("corrupt.png", b"\x89PNG\r\n\x1a\nbad", "image/png")},
        ).status_code
        assert report["negative_cases"]["corrupted_image"] == 422
        report["negative_cases"]["unsupported_format"] = m.post(
            f"/api/analyses/{did}/images",
            files={"file": ("anim.gif", b"GIF89a", "image/gif")},
        ).status_code
        assert report["negative_cases"]["unsupported_format"] == 422
        report["negative_cases"]["empty_file"] = m.post(
            f"/api/analyses/{did}/images",
            files={"file": ("empty.png", b"", "image/png")},
        ).status_code
        assert report["negative_cases"]["empty_file"] == 422

        blurry_bytes = make_label(
            ["Product: Blurry Pack", "Net Quantity: 100 g", "MRP: ₹ 25.00"],
            "BLUR",
            blur=4.5,
        )
        blur_done, _ = upload_and_submit(
            m,
            "Blurry photo",
            {"category": "Food", "origin": "domestic"},
            [("Front", "blur.png", blurry_bytes, "image/png")],
        )
        report["negative_cases"]["blurry_outcome"] = blur_done["outcome"]
        assert blur_done["status"] == "completed" and blur_done["outcome"] != "Pass"

        p1 = make_label(
            ["Product: Conflict Chips", "Net Quantity: 100 g", "MRP: Rs. 20.00"],
            "PACK A",
        )
        p2 = make_label(["MRP: Rs. 30.00"], "PACK B")
        conf_done, _ = upload_and_submit(
            m,
            "Conflict test",
            {"category": "Food", "origin": "domestic"},
            [("Front", "c1.png", p1, "image/png"), ("Back", "c2.png", p2, "image/png")],
        )
        report["negative_cases"]["conflict_outcome"] = conf_done["outcome"]
        assert conf_done["outcome"] == "Unverified" and conf_done["needs_review"]

        report["negative_cases"]["missing_csrf"] = httpx.post(
            f"{BASE}/api/demo", json={"role": "manufacturer"}
        ).status_code
        assert report["negative_cases"]["missing_csrf"] == 403

        # 5. Concurrent submissions isolation (5 simultaneous analyses)
        def submit_one(i: int) -> tuple[int, str, str]:
            with httpx.Client(base_url=BASE, headers=HEADERS, timeout=30) as wc:
                login(wc, "inspector")
                img_b = make_label(
                    [
                        f"Product: BatchItem{i}",
                        f"Net Quantity: {(i + 1) * 10} g",
                        f"MRP: Rs. {(i + 1) * 5}.00",
                    ],
                    f"ITEM {i}",
                )
                res, _ = upload_and_submit(
                    wc,
                    f"Concurrent-{i}",
                    {"category": "Food", "origin": "domestic"},
                    [("Front", f"item{i}.png", img_b, "image/png")],
                )
                return i, res["id"], res["name"]

        with ThreadPoolExecutor(max_workers=5) as ex:
            conc = list(ex.map(submit_one, range(5)))
        report["concurrency"] = {
            "count": len(conc),
            "unique_ids": len({x[1] for x in conc}),
            "names_intact": all(x[2] == f"Concurrent-{x[0]}" for x in conc),
        }
        assert (
            report["concurrency"]["unique_ids"] == 5
            and report["concurrency"]["names_intact"]
        )

    # 6. Cross-user isolation
    with httpx.Client(base_url=BASE, headers=HEADERS, timeout=20) as unauth:
        report["isolation"]["unauth_report"] = unauth.get(
            f"/api/analyses/{oats_id}"
        ).status_code
        report["isolation"]["unauth_image"] = unauth.get(
            f"/api/images/{img_id}"
        ).status_code
        assert (
            report["isolation"]["unauth_report"] == 401
            and report["isolation"]["unauth_image"] == 401
        )
    for role in ("inspector", "maintainer", "consumer"):
        with httpx.Client(base_url=BASE, headers=HEADERS, timeout=20) as other:
            login(other, role)
            report["isolation"][f"{role}_report"] = other.get(
                f"/api/analyses/{oats_id}"
            ).status_code
            report["isolation"][f"{role}_pdf"] = other.get(
                f"/api/analyses/{oats_id}/report.pdf"
            ).status_code
            report["isolation"][f"{role}_image"] = other.get(
                f"/api/images/{img_id}"
            ).status_code
            assert report["isolation"][f"{role}_report"] == 404
            assert report["isolation"][f"{role}_pdf"] == 404
            assert report["isolation"][f"{role}_image"] == 404

    # 7. Restart web, then restart db + objects, verify persistence
    if not args.skip_restart:
        compose_cmd = ["docker", "compose"]
        project = os.getenv("COMPOSE_PROJECT", "").strip()
        if project:
            compose_cmd.extend(["-p", project])
        for action, svcs in [
            ("web_restart", ["web"]),
            ("db_objects_restart", ["db", "objects"]),
        ]:
            subprocess.run([*compose_cmd, "restart", *svcs], check=True)
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                try:
                    r = httpx.get(f"{BASE}/health", timeout=4)
                    if (
                        r.status_code == 200
                        and r.json()["database"] == "postgresql"
                        and r.json()["object_storage"] == "minio"
                    ):
                        break
                except Exception:
                    pass
                time.sleep(1)
            else:
                raise AssertionError(f"Stack did not recover after {action}")
            with httpx.Client(base_url=BASE, headers=HEADERS, timeout=20) as m:
                login(m, "manufacturer")
                after = (
                    m.get(f"/api/analyses/{oats_id}/report.json")
                    .raise_for_status()
                    .json()
                )
                img_after = m.get(f"/api/images/{img_id}").raise_for_status().content
                ok = (after == oats_json) and img_after.startswith(b"\x89PNG")
                report["persistence"][action] = {
                    "snapshot_identical": after == oats_json,
                    "image_accessible": img_after.startswith(b"\x89PNG"),
                }
                print(f"PERSISTENCE {action}:", report["persistence"][action])
                assert ok

    report["benchmark_totals"] = {
        "exact_hits": exact_hits,
        "total_fields": total_fields,
    }
    print("SUMMARY:", json.dumps(report["benchmark_totals"]))

    output_path = os.getenv("E2E_OUTPUT", "").strip()
    if output_path:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print("WROTE:", out)


if __name__ == "__main__":
    main()
