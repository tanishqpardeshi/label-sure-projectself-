"""Phase 5 compliance engine, registry, applicability, sandbox, RBAC, versioning,
and Alembic migration tests. All legal approvals remain synthetic test actors only;
passing software tests NEVER constitute legal approval.
"""

from __future__ import annotations

import io
import os
from collections import Counter

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from backend import compliance, core, models, pdf

_HEADERS = {"X-LabelSure": "1"}
_BASE_CTX = {
    "category": "Food",
    "origin": "domestic",
    "package": "Retail",
    "prepackaged": True,
    "jurisdiction": "IN",
    "date": "2026-12-25",
}


def _fld(k: str, v: str, u: str = "", conf: float | None = 0.96, issue: str = "", raw: str = "", details: dict | None = None, rids: list[str] | None = None) -> dict:
    return {
        "key": k,
        "value": v,
        "unit": u,
        "confidence": conf,
        "region_ids": ["r1"] if rids is None else rids,
        "issue": issue,
        "raw": raw or v,
        "source": "ocr",
        "details": details or {},
    }


def test_legal_review_csv_preserves_45_entries_and_zero_auto_approvals():
    rows = compliance.load_legal_review_csv()
    assert len(rows) == 45
    assert len({r["ID"] for r in rows}) == 45
    src_counts = Counter(r["Source status"] for r in rows)
    assert src_counts["SOURCE_VERIFIED"] == 43
    assert src_counts["SOURCE_IDENTIFIED"] == 2
    assert src_counts["SOURCE_PENDING"] == 0
    app_counts = Counter(r["Approval status"] for r in rows)
    assert app_counts["PENDING_HUMAN_REVIEW"] == 45
    assert app_counts["APPROVED"] == 0
    assert app_counts["ACTIVE"] == 0
    assert all(not r["Reviewer"].strip() for r in rows)
    assert all(not r["Review date"].strip() for r in rows)


def test_all_13_rule_families_present_inactive_and_fixtures_pass():
    ids = [r["rule_id"] for r in compliance.DRAFT_REGULATORY_RULES]
    assert ids == [f"R-{i:02d}" for i in range(1, 14)]
    assert all(r["active"] is False for r in compliance.DRAFT_REGULATORY_RULES)
    assert all(r["approval_status"] == "PENDING_HUMAN_REVIEW" for r in compliance.DRAFT_REGULATORY_RULES)
    # R-12 must stay in separate FSSAI framework (not LMPC).
    r12 = next(r for r in compliance.DRAFT_REGULATORY_RULES if r["rule_id"] == "R-12")
    assert r12["legal_framework"] == "FSSAI"

    res = compliance.run_rule_fixtures()
    assert res["total"] >= 30
    assert res["passed"] == res["total"], [f for f in res["fixtures"] if not f["passed"]]
    assert res["valid"] is True


def test_applicability_states_exemptions_and_effective_date_boundaries():
    r04 = next(r for r in compliance.DRAFT_REGULATORY_RULES if r["rule_id"] == "R-04")
    r10 = next(r for r in compliance.DRAFT_REGULATORY_RULES if r["rule_id"] == "R-10")
    r12 = next(r for r in compliance.DRAFT_REGULATORY_RULES if r["rule_id"] == "R-12")

    # Effective-date boundary: R-04 inserted w.e.f. 2022-10-01.
    st_before, _ = compliance.evaluate_applicability(r04, {**_BASE_CTX, "date": "2022-09-30"})
    st_on, _ = compliance.evaluate_applicability(r04, {**_BASE_CTX, "date": "2022-10-01"})
    assert st_before == "NOT_APPLICABLE"
    assert st_on == "APPLICABLE"

    # Industrial / institutional consumer pack exemption (LMPC Rule 3).
    st_ind, _ = compliance.evaluate_applicability(r04, {**_BASE_CTX, "package": "Industrial"})
    assert st_ind == "EXEMPT"

    # Bulk > 25 kg exemption.
    st_bulk, _ = compliance.evaluate_applicability(r04, _BASE_CTX, [_fld("net_quantity", "30", "kg")])
    assert st_bulk == "EXEMPT"

    # Explicit exemption string.
    st_exc, _ = compliance.evaluate_applicability(r04, {**_BASE_CTX, "exception": "Rule 26 small pack"})
    assert st_exc == "EXEMPT"

    # Missing context stays CONTEXT_REQUIRED (never assumed!).
    st_miss, _ = compliance.evaluate_applicability(r10, {**_BASE_CTX, "origin": "unknown"})
    assert st_miss == "CONTEXT_REQUIRED"

    # Non-food skips FSSAI R-12 as NOT_APPLICABLE (never Pass!).
    st_nf, _ = compliance.evaluate_applicability(r12, {**_BASE_CTX, "category": "Cosmetics"})
    assert st_nf == "NOT_APPLICABLE"

    # SOURCE_PENDING gate.
    st_sp, _ = compliance.evaluate_applicability({**r04, "source_status": "SOURCE_PENDING"}, _BASE_CTX)
    assert st_sp == "SOURCE_PENDING"


def test_sandbox_never_claims_compliant_and_demotes_unapproved_failures():
    # Zero quantity on draft rule must NOT produce official Fail or Compliant!
    res = compliance.evaluate_sandbox(
        None,
        [_fld("net_quantity", "0", "g")],
        _BASE_CTX,
        [{"id": "r1"}],
        mode="draft_simulation",
    )
    assert res["banner"] == compliance.SANDBOX_BANNER
    assert res["overall_outcome"] == "No approved applicable rules"
    assert res["approved_applicable_count"] == 0
    assert res["simulation_only"] is True
    r02 = next(f for f in res["draft_simulation_findings"] if f["rule_id"] == "R-02")
    assert r02["outcome"] == "Warning"
    assert r02["details"].get("demoted_from_fail_because_unapproved") is True
    assert r02["human_review_required"] is True

    # Approved_only mode excludes ALL unapproved drafts.
    off = compliance.evaluate_sandbox(None, [_fld("net_quantity", "250", "g")], _BASE_CTX, [{"id": "r1"}], mode="approved_only")
    assert off["approved_applicable_count"] == 0
    assert off["overall_outcome"] == "No approved applicable rules"
    assert off["counts"]["verified_findings"] == 0


def test_conflicting_candidates_low_conf_and_missing_evidence_stay_unverified():
    r03 = next(r for r in compliance.DRAFT_REGULATORY_RULES if r["rule_id"] == "R-03")
    res_conf = compliance.evaluate_sandbox(
        [r03],
        [_fld("mrp", "50.00", "INR"), _fld("mrp", "60.00", "INR")],
        _BASE_CTX,
        [{"id": "r1"}],
    )
    assert res_conf["draft_simulation_findings"][0]["outcome"] == "Unverified"

    res_no_ev = compliance.evaluate_sandbox([r03], [_fld("mrp", "50.00", "INR", rids=[])], _BASE_CTX, [{"id": "r1"}])
    assert res_no_ev["draft_simulation_findings"][0]["outcome"] == "Unverified"


def test_r11_never_guesses_mm_and_r13_requires_calibrated_hardware():
    r11 = next(r for r in compliance.DRAFT_REGULATORY_RULES if r["rule_id"] == "R-11")
    r13 = next(r for r in compliance.DRAFT_REGULATORY_RULES if r["rule_id"] == "R-13")

    res11 = compliance.evaluate_sandbox([r11], [_fld("net_quantity", "250", "g"), _fld("mrp", "50", "INR")], _BASE_CTX, [{"id": "r1"}])
    assert res11["draft_simulation_findings"][0]["outcome"] == "Unverified"
    assert "pixel" in res11["draft_simulation_findings"][0]["reason"].lower()

    res13_no_hw = compliance.evaluate_sandbox([r13], [_fld("net_quantity", "250", "g")], _BASE_CTX, [{"id": "r1"}])
    assert res13_no_hw["draft_simulation_findings"][0]["outcome"] == "Unverified"

    res13_uncal = compliance.evaluate_sandbox([r13], [_fld("net_quantity", "250", "g")], _BASE_CTX, [{"id": "r1"}], hardware={"calibrated": False, "net_weight_g": 248, "mpe_tolerance_g": 9})
    assert res13_uncal["draft_simulation_findings"][0]["outcome"] == "Unverified"


def test_compliance_api_rbac_separation_of_duties_and_version_preservation(tmp_path):
    db_file = tmp_path / "p5_api.sqlite"
    prev_db = core.database
    eng = core.connect(f"sqlite:///{db_file}")
    core.database = eng
    prev_env = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file}"
    try:
        from backend.main import app

        core.bootstrap()
        # Add a second maintainer to test separation of duties.
        with Session(eng) as s:
            m2 = models.User(email="maintainer2@demo.invalid", name="Second Reviewer", role="maintainer")
            s.add(m2)
            s.commit()
            m2_id = m2.id

        with TestClient(app) as client:
            # 1. Manufacturer can read registry & run sandbox, CANNOT create/edit/publish rules.
            assert client.post("/api/demo", headers=_HEADERS, json={"role": "manufacturer"}).status_code == 200
            reg = client.get("/api/compliance/registry")
            assert reg.status_code == 200
            assert reg.json()["counts"]["sources_total"] == 45
            assert reg.json()["counts"]["source_verified"] == 43
            assert reg.json()["counts"]["rules_approved"] == 0
            assert reg.json()["counts"]["rules_active"] == 0

            assert client.post("/api/compliance/rules", headers=_HEADERS, json={"rule_id": "R-99", "title": "Bad", "framework_code": "LMPC", "source_code": "PC-05", "operator": "presence", "required_inputs": ["product_name"]}).status_code == 403
            assert client.get("/api/compliance/rules").status_code == 403

            sb = client.post(
                "/api/compliance/sandbox/evaluate",
                headers=_HEADERS,
                json={
                    "fields": [_fld("net_quantity", "250", "g"), _fld("mrp", "50.00", "INR", raw="MRP: ₹50.00 (incl. of all taxes)")],
                    "regions": [{"id": "r1"}],
                    "context": _BASE_CTX,
                },
            )
            assert sb.status_code == 200
            assert sb.json()["banner"] == compliance.SANDBOX_BANNER
            assert sb.json()["overall_outcome"] == "No approved applicable rules"

            # 2. Maintainer can list R-01..R-13, reject invalid operator, enforce separation of duties.
            client.post("/api/logout", headers=_HEADERS)
            assert client.post("/api/demo", headers=_HEADERS, json={"role": "maintainer"}).status_code == 200
            rules = client.get("/api/compliance/rules").json()["items"]
            assert len(rules) == 13

            bad_op = client.post(
                "/api/compliance/rules",
                headers=_HEADERS,
                json={"rule_id": "R-99", "title": "Eval hack", "framework_code": "LMPC", "source_code": "PC-05", "operator": "exec_python", "required_inputs": ["product_name"]},
            )
            assert bad_op.status_code == 422

            r02 = next(r for r in rules if r["rule_id"] == "R-02")
            fx = client.post(f"/api/compliance/rules/{r02['id']}/fixtures/run", headers=_HEADERS)
            assert fx.status_code == 200 and fx.json()["valid"] is True

            # Cannot publish directly from draft.
            assert client.post(f"/api/compliance/rules/{r02['id']}/publish", headers=_HEADERS, json={"reason": "Skip review"}).status_code == 409

            # Submit for review -> self-approval MUST fail (409).
            assert client.post(f"/api/compliance/rules/{r02['id']}/submit", headers=_HEADERS, json={"reason": "Ready for legal review"}).status_code == 200
            assert client.post(f"/api/compliance/rules/{r02['id']}/decision", headers=_HEADERS, json={"decision": "approve", "reason": "Self approve attempt"}).status_code == 409

            # Cannot approve a SOURCE_IDENTIFIED rule (R-10 / PC-04).
            r10 = next(r for r in rules if r["rule_id"] == "R-10")
            assert client.post(f"/api/compliance/rules/{r10['id']}/submit", headers=_HEADERS, json={"reason": "Submit R-10"}).status_code == 200

            # Log in as second maintainer directly via session cookie.
            with Session(eng) as s:
                import secrets
                tok = secrets.token_urlsafe(32)
                s.add(models.LoginSession(id=core.digest(tok), user_id=m2_id, expires_at="2099-01-01T00:00:00+00:00"))
                s.commit()
            client.cookies.set("ls_session", tok)

            # R-10 rejected on approval because source_status != SOURCE_VERIFIED.
            assert client.post(f"/api/compliance/rules/{r10['id']}/decision", headers=_HEADERS, json={"decision": "approve", "reason": "Test source gate"}).status_code == 409

            # R-02 approved by second actor & published!
            assert client.post(f"/api/compliance/rules/{r02['id']}/decision", headers=_HEADERS, json={"decision": "approve", "reason": "Test approval by second actor"}).status_code == 200
            pub = client.post(f"/api/compliance/rules/{r02['id']}/publish", headers=_HEADERS, json={"reason": "Test publication"})
            assert pub.status_code == 200 and pub.json()["state"] == "published" and pub.json()["active"] is True

            # Audit history captured full lifecycle.
            hist = client.get(f"/api/compliance/rules/{r02['id']}/history")
            assert hist.status_code == 200
            actions = {h["action"] for h in hist.json()}
            assert {"submit_review", "approve", "publish"}.issubset(actions)
    finally:
        core.database = prev_db
        if prev_env is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev_env


def test_alembic_upgrade_downgrade_upgrade_and_pdf_explainability(tmp_path):
    db_path = tmp_path / "mig_test.sqlite"
    prev_db = core.database
    eng = create_engine(f"sqlite:///{db_path}")
    core.database = eng
    try:
        cfg = Config("alembic.ini")
        command.upgrade(cfg, "head")
        tables_head = set(inspect(eng).get_table_names())
        for tbl in ("regulatory_frameworks", "regulatory_sources", "compliance_rule_records", "rule_test_fixtures", "compliance_approvals"):
            assert tbl in tables_head

        command.downgrade(cfg, "755cb25bbd57")
        tables_down = set(inspect(eng).get_table_names())
        assert "regulatory_sources" not in tables_down
        assert "analyses" in tables_down  # Existing tables preserved!

        command.upgrade(cfg, "head")
        assert "regulatory_sources" in set(inspect(eng).get_table_names())
    finally:
        core.database = prev_db

    # PDF renders new explainability lines cleanly.
    snap = {
        "id": "p5test01",
        "mode": "demo",
        "name": "Demo Pack",
        "version": 1,
        "outcome": "Pass",
        "needs_review": False,
        "created_at": "2026-12-25T00:00:00+00:00",
        "completed_at": "2026-12-25T00:00:01+00:00",
        "context": {"category": "Food", "origin": "domestic", "jurisdiction": "IN", "date": "2026-12-25"},
        "pack": {"threshold": 0.85},
        "counts": {"Pass": 1, "Fail": 0, "Warning": 0, "Unverified": 0},
        "checks": [
            {
                "id": "DEMO-QTY",
                "version": 1,
                "title": "Positive net quantity",
                "source": "LabelSure synthetic fixtures",
                "clause": "DEMO-QTY",
                "severity": "blocking",
                "applicability": "Category Food, active on 2026-12-25.",
                "condition": "Net quantity > 0 in a recognised unit",
                "confidence": 0.96,
                "threshold": 0.85,
                "outcome": "Pass",
                "reason": "Evidence satisfies the check.",
                "correction": "No change suggested.",
                "region_ids": [],
                "inputs": [],
            }
        ],
        "exclusions": [{"id": "DEMO-EX", "title": "Excluded sample", "reason": "Origin mismatch"}],
        "fields": [],
        "regions": [],
        "images": [],
        "engines": ["tesseract"],
        "codes": [],
        "notices": [],
    }
    raw_pdf = pdf.render(snap, lambda _: b"")
    assert raw_pdf.startswith(b"%PDF") and len(raw_pdf) > 2000


    # Synthetic demo snapshot only. Draft simulation must never become a PDF finding.
    common = snap["checks"][0]
    price = dict(common, id="DEMO-PRICE", title="Unit price comparison",
                 outcome="Warning", condition="40 INR / 120 g to two decimal places",
                 reason="Expected 0.33 INR/g, printed 0.50 INR/g.",
                 correction="Review the printed unit price.")
    contact = dict(common, id="DEMO-CONTACT", title="Consumer care",
                   outcome="Unverified", condition="Readable contact details",
                   confidence=None, reason="Contact panel cropped.",
                   correction="Rescan the full panel.")
    mixed = dict(snap, checks=[price, contact], outcome="Warning", needs_review=True,
                 counts={"Pass": 0, "Warning": 1, "Unverified": 1, "Fail": 0},
                 draft_simulation_findings=[{"title": "HIDDEN-DRAFT"}])
    reader = PdfReader(io.BytesIO(pdf.render(mixed, lambda _: b"")))
    text = " ".join(" ".join(page.extract_text() for page in reader.pages).split())
    for item in ("Warning", "Unverified", "0.33", "0.50", "Contact panel cropped",
                 "Rescan the full panel", "DEMO-PRICE", "DEMO-CONTACT"):
        assert item in text
    assert "HIDDEN-DRAFT" not in text
