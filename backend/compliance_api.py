"""Phase 5 regulatory registry, rule-governance CRUD, approval workflow, and sandbox API.

All draft rules remain strictly inactive until approved by a separate authorised
maintainer actor and explicitly published. Existing /api/rules demo workflow stays intact.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import compliance
from .core import accessible, allow, audit, current, db
from .models import (
    ComplianceApproval,
    ComplianceRuleRecord,
    RegulatoryFramework,
    RegulatorySource,
    RuleTestFixture,
    User,
    now,
)

router = APIRouter(prefix="/api/compliance")
DB = Annotated[Session, Depends(db)]
Actor = Annotated[User, Depends(current)]

FRAMEWORKS = (
    ("LMPC", "Legal Metrology (Packaged Commodities) Rules, 2011", "Department of Consumer Affairs", "IN", "https://consumeraffairs.gov.in/pages/legal-metrology-act"),
    ("LM_ACT", "Legal Metrology Act, 2009 & General Rules, 2011", "Department of Consumer Affairs", "IN", "https://consumeraffairs.gov.in/pages/legal-metrology-act"),
    ("FSSAI", "FSSAI Labelling, Display & Claims Regulations", "Food Safety and Standards Authority of India", "IN", "https://www.fssai.gov.in/cms/food-safety-and-standards-regulations.php"),
    ("CP_ECOM", "Consumer Protection Act, 2019 & E-Commerce Rules", "Department of Consumer Affairs", "IN", "https://consumeraffairs.gov.in/pages/consumer-protection-act"),
    ("BIS", "Bureau of Indian Standards Act, 2016", "Bureau of Indian Standards", "IN", "https://www.bis.gov.in/product-certification/products-under-compulsory-certification/?lang=en"),
    ("STATE", "State Legal Metrology Enforcement Rules", "State Legal Metrology Departments", "IN-STATE", "https://lmd.kerala.gov.in/acts-and-rules/"),
)


def _source_framework(source_id: str) -> str:
    prefix = source_id.split("-")[0]
    return {
        "PC": "LMPC",
        "LM": "LM_ACT",
        "GR": "LM_ACT",
        "FS": "FSSAI",
        "AC": "FSSAI",
        "CP": "CP_ECOM",
        "EC": "CP_ECOM",
        "BIS": "BIS",
        "ST": "STATE",
        "KL": "STATE",
    }.get(prefix, "LMPC")


def seed_regulatory_registry(s: Session) -> None:
    """Idempotently seed frameworks, 45 LEGAL_REVIEW.csv sources, and R-01..R-13 drafts."""
    for code, name, authority, jur, url in FRAMEWORKS:
        if not s.scalar(select(RegulatoryFramework).filter_by(code=code)):
            s.add(RegulatoryFramework(code=code, name=name, authority=authority, jurisdiction=jur, official_url=url))
    s.flush()

    for row in compliance.load_legal_review_csv():
        code = row["ID"].strip()
        if not code or s.scalar(select(RegulatorySource).filter_by(code=code)):
            continue
        s.add(
            RegulatorySource(
                code=code,
                framework_code=_source_framework(code),
                topic=row["Topic"],
                clause=row["Candidate clause"],
                official_url=row["Official index"],
                gazette_ref=row["Exact gazette source"],
                amendment_ref=row["Amendment reference"],
                publication_date=row["Publication date"],
                effective_from=row["Effective from"],
                effective_to=row["Effective through"],
                source_status=row["Source status"],
                implementation_status=row["Implementation status"],
                approval_status=row["Approval status"],
                meta={
                    "applicable_categories": row["Applicable categories"],
                    "exceptions": row["Exceptions"],
                    "required_inputs": row["Required inputs"],
                    "validation_method": row["Validation method"],
                    "evidence_requirements": row["Evidence requirements"],
                    "interpretation_limitations": row["Interpretation limitations"],
                    "outstanding_clarification": row["Outstanding clarification"],
                    "test_cases": row["Test cases"],
                },
            )
        )
    s.flush()

    for r in compliance.DRAFT_REGULATORY_RULES:
        exists = s.scalar(select(ComplianceRuleRecord).filter_by(rule_id=r["rule_id"], version=r["version"]))
        if exists:
            continue
        rec = ComplianceRuleRecord(
            rule_id=r["rule_id"],
            version=r["version"],
            title=r["title"],
            framework_code=r["legal_framework"],
            source_code=r["source_code"],
            operator=r["operator"],
            severity=r["severity"],
            state="draft",
            approval_status="PENDING_HUMAN_REVIEW",
            definition=deepcopy(r),
            applicability=deepcopy(r["applicability"]),
            exemptions=list(r["exemptions"]),
        )
        s.add(rec)
        s.flush()
        for fx in compliance.build_rule_fixtures(r["rule_id"]):
            s.add(
                RuleTestFixture(
                    rule_record_id=rec.id,
                    name=fx["name"],
                    input_payload={"fields": fx["fields"], "regions": fx["regions"], "hardware": fx.get("hardware")},
                    context=fx["context"],
                    expected_outcome=fx["expected"],
                )
            )
    s.commit()


def _serialize_rule(rec: ComplianceRuleRecord, s: Session | None = None, *, include_details: bool = False) -> dict:
    out = {
        "id": rec.id,
        "rule_id": rec.rule_id,
        "version": rec.version,
        "title": rec.title,
        "framework_code": rec.framework_code,
        "source_code": rec.source_code,
        "operator": rec.operator,
        "severity": rec.severity,
        "state": rec.state,
        "approval_status": rec.approval_status,
        "active": rec.state == "published" and rec.approval_status in ("APPROVED", "ACTIVE"),
        "definition": rec.definition,
        "applicability": rec.applicability,
        "exemptions": rec.exemptions,
        "created_by": rec.created_by,
        "submitted_by": rec.submitted_by,
        "reviewer_id": rec.reviewer_id,
        "review_note": rec.review_note,
        "decided_at": rec.decided_at,
        "published_at": rec.published_at,
        "created_at": rec.created_at,
    }
    if include_details and s is not None:
        out["fixtures"] = [
            {
                "id": fx.id,
                "name": fx.name,
                "expected_outcome": fx.expected_outcome,
                "last_actual": fx.last_actual,
                "last_passed": fx.last_passed,
                "last_run_at": fx.last_run_at,
            }
            for fx in s.scalars(select(RuleTestFixture).filter_by(rule_record_id=rec.id))
        ]
        out["history"] = [
            {
                "id": ev.id,
                "actor_id": ev.actor_id,
                "action": ev.action,
                "reason": ev.reason,
                "previous_state": ev.previous_state,
                "new_state": ev.new_state,
                "created_at": ev.created_at,
            }
            for ev in s.scalars(
                select(ComplianceApproval)
                .filter_by(rule_record_id=rec.id)
                .order_by(ComplianceApproval.created_at.desc())
            )
        ]
    return out


def registry_counts(s: Session) -> dict:
    sources = list(s.scalars(select(RegulatorySource)))
    rules = list(s.scalars(select(ComplianceRuleRecord)))
    return {
        "sources_total": len(sources),
        "source_verified": sum(1 for x in sources if x.source_status == "SOURCE_VERIFIED"),
        "source_identified": sum(1 for x in sources if x.source_status == "SOURCE_IDENTIFIED"),
        "source_pending": sum(1 for x in sources if x.source_status == "SOURCE_PENDING"),
        "sources_approved": sum(1 for x in sources if x.approval_status in ("APPROVED", "ACTIVE")),
        "rule_records_total": len(rules),
        "rule_families_implemented": len({r.rule_id for r in rules}),
        "rules_approved": sum(1 for r in rules if r.approval_status in ("APPROVED", "ACTIVE")),
        "rules_active": sum(1 for r in rules if r.state == "published" and r.approval_status in ("APPROVED", "ACTIVE")),
    }


@router.get("/registry")
def get_registry(
    framework: str = "",
    source_status: str = "",
    q: str = "",
    s: DB = ...,
    user: Actor = ...,
):
    allow(user, "maintainer", "inspector", "manufacturer")
    fw = [
        {"code": f.code, "name": f.name, "authority": f.authority, "jurisdiction": f.jurisdiction, "official_url": f.official_url}
        for f in s.scalars(select(RegulatoryFramework).order_by(RegulatoryFramework.code))
    ]
    query = select(RegulatorySource)
    if framework:
        query = query.where(RegulatorySource.framework_code == framework)
    if source_status:
        query = query.where(RegulatorySource.source_status == source_status)
    if q:
        query = query.where(
            or_(
                RegulatorySource.code.icontains(q, autoescape=True),
                RegulatorySource.topic.icontains(q, autoescape=True),
                RegulatorySource.clause.icontains(q, autoescape=True),
            )
        )
    sources = [
        {
            "code": x.code,
            "framework_code": x.framework_code,
            "topic": x.topic,
            "clause": x.clause,
            "official_url": x.official_url,
            "gazette_ref": x.gazette_ref,
            "amendment_ref": x.amendment_ref,
            "publication_date": x.publication_date,
            "effective_from": x.effective_from,
            "effective_to": x.effective_to,
            "source_status": x.source_status,
            "implementation_status": x.implementation_status,
            "approval_status": x.approval_status,
            **x.meta,
        }
        for x in s.scalars(query.order_by(RegulatorySource.code))
    ]
    return {"counts": registry_counts(s), "frameworks": fw, "sources": sources}


@router.get("/rules")
def list_rules(
    framework: str = "",
    state: str = "",
    category: str = "",
    q: str = "",
    s: DB = ...,
    user: Actor = ...,
):
    allow(user, "maintainer", "inspector")
    query = select(ComplianceRuleRecord)
    if framework:
        query = query.where(ComplianceRuleRecord.framework_code == framework)
    if state:
        query = query.where(ComplianceRuleRecord.state == state)
    if q:
        query = query.where(
            or_(
                ComplianceRuleRecord.rule_id.icontains(q, autoescape=True),
                ComplianceRuleRecord.title.icontains(q, autoescape=True),
                ComplianceRuleRecord.source_code.icontains(q, autoescape=True),
            )
        )
    rows = list(s.scalars(query.order_by(ComplianceRuleRecord.rule_id, ComplianceRuleRecord.version.desc())))
    if category:
        cat_l = category.strip().casefold()
        rows = [r for r in rows if str((r.applicability or {}).get("category", "*")).casefold() in ("*", cat_l)]
    return {"counts": registry_counts(s), "items": [_serialize_rule(r, s, include_details=True) for r in rows]}


@router.get("/rules/{record_id}")
def get_rule(record_id: str, s: DB, user: Actor):
    allow(user, "maintainer", "inspector")
    rec = s.get(ComplianceRuleRecord, record_id)
    if not rec:
        raise HTTPException(404, "Rule record unavailable.")
    versions = [
        _serialize_rule(v)
        for v in s.scalars(
            select(ComplianceRuleRecord)
            .filter_by(rule_id=rec.rule_id)
            .order_by(ComplianceRuleRecord.version.desc())
        )
    ]
    return {**_serialize_rule(rec, s, include_details=True), "versions": versions}


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CreateRuleDraft(_Body):
    rule_id: str = Field(min_length=2, max_length=24)
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=600)
    framework_code: str = Field(min_length=2, max_length=24)
    source_code: str = Field(min_length=2, max_length=24)
    operator: str = Field(min_length=2, max_length=48)
    severity: Literal["blocking", "advisory"] = "advisory"
    required_inputs: list[str] = Field(min_length=1, max_length=12)
    applicability: dict = Field(default_factory=dict)
    exemptions: list[str] = Field(default_factory=list, max_length=20)
    effective_from: str = ""
    effective_to: str = ""
    rationale_template: str = Field(default="", max_length=500)
    correction_template: str = Field(default="", max_length=500)
    pattern: str = Field(default="", max_length=200)


class EditRuleDraft(_Body):
    title: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=600)
    severity: Literal["blocking", "advisory"] | None = None
    applicability: dict | None = None
    exemptions: list[str] | None = None
    rationale_template: str | None = Field(default=None, max_length=500)
    correction_template: str | None = Field(default=None, max_length=500)
    effective_from: str | None = None
    effective_to: str | None = None


class NoteBody(_Body):
    reason: str = Field(min_length=3, max_length=1000)


class DecisionBody(_Body):
    decision: Literal["approve", "reject"]
    reason: str = Field(min_length=5, max_length=1000)


class SandboxRequest(_Body):
    analysis_id: str = ""
    fields: list[dict] = Field(default_factory=list)
    regions: list[dict] = Field(default_factory=list)
    context: dict = Field(default_factory=dict)
    hardware: dict | None = None
    rule_ids: list[str] = Field(default_factory=list)


@router.post("/rules")
def create_rule_draft(body: CreateRuleDraft, s: DB, user: Actor):
    allow(user, "maintainer")
    if body.operator not in compliance.CONTROLLED_OPERATORS:
        raise HTTPException(422, "Unsupported operator. Arbitrary code execution is prohibited.")
    if not s.scalar(select(RegulatoryFramework).filter_by(code=body.framework_code)):
        raise HTTPException(422, "Unknown regulatory framework.")
    src = s.scalar(select(RegulatorySource).filter_by(code=body.source_code))
    if not src:
        raise HTTPException(422, "Unknown regulatory source.")
    next_ver = (s.scalar(select(func.max(ComplianceRuleRecord.version)).filter_by(rule_id=body.rule_id)) or 0) + 1
    defn = {
        "rule_id": body.rule_id,
        "version": next_ver,
        "title": body.title,
        "description": body.description,
        "legal_framework": body.framework_code,
        "regulatory_reference": f"{src.clause}, {src.framework_code}",
        "source_code": src.code,
        "source_url": src.official_url,
        "gazette_ref": src.gazette_ref,
        "amendment_ref": src.amendment_ref,
        "effective_from": body.effective_from or src.effective_from,
        "effective_to": body.effective_to or src.effective_to,
        "operator": body.operator,
        "required_inputs": body.required_inputs,
        "severity": body.severity,
        "confidence_threshold": 0.85,
        "applicability": body.applicability,
        "exemptions": body.exemptions,
        "rationale_template": body.rationale_template,
        "correction_template": body.correction_template,
        "pattern": body.pattern,
        "source_status": src.source_status,
        "implementation_status": "IMPLEMENTED_DRAFT",
        "approval_status": "PENDING_HUMAN_REVIEW",
        "active": False,
    }
    rec = ComplianceRuleRecord(
        rule_id=body.rule_id,
        version=next_ver,
        title=body.title,
        framework_code=body.framework_code,
        source_code=src.code,
        operator=body.operator,
        severity=body.severity,
        state="draft",
        approval_status="PENDING_HUMAN_REVIEW",
        definition=defn,
        applicability=body.applicability,
        exemptions=body.exemptions,
        created_by=user.id,
    )
    s.add(rec)
    s.flush()
    s.add(ComplianceApproval(rule_record_id=rec.id, actor_id=user.id, action="create_draft", reason="Draft created", previous_state="", new_state="draft"))
    audit(s, user.id, "compliance.rule.create", rec.id)
    s.commit()
    return _serialize_rule(rec, s, include_details=True)


@router.put("/rules/{record_id}")
def edit_rule_draft(record_id: str, body: EditRuleDraft, s: DB, user: Actor):
    allow(user, "maintainer")
    rec = s.get(ComplianceRuleRecord, record_id, with_for_update=True)
    if not rec:
        raise HTTPException(404, "Rule record unavailable.")
    if rec.state != "draft":
        raise HTTPException(409, "Only draft rules may be edited. Create a new version instead.")
    defn = deepcopy(rec.definition)
    for field in ("title", "description", "severity", "rationale_template", "correction_template", "effective_from", "effective_to"):
        val = getattr(body, field)
        if val is not None:
            defn[field] = val
            if field in ("title", "severity"):
                setattr(rec, field, val)
    if body.applicability is not None:
        rec.applicability = body.applicability
        defn["applicability"] = body.applicability
    if body.exemptions is not None:
        rec.exemptions = body.exemptions
        defn["exemptions"] = body.exemptions
    rec.definition = defn
    audit(s, user.id, "compliance.rule.edit", rec.id)
    s.commit()
    return _serialize_rule(rec, s, include_details=True)


@router.post("/rules/{record_id}/fixtures/run")
def run_fixtures(record_id: str, s: DB, user: Actor):
    allow(user, "maintainer")
    rec = s.get(ComplianceRuleRecord, record_id, with_for_update=True)
    if not rec:
        raise HTTPException(404, "Rule record unavailable.")
    res = compliance.run_rule_fixtures(rec.rule_id, rule_override={**rec.definition, "active": False, "approval_status": "PENDING_HUMAN_REVIEW"})
    stamp = now()
    by_name = {f["name"]: f for f in res["fixtures"]}
    for fx in s.scalars(select(RuleTestFixture).filter_by(rule_record_id=rec.id)):
        if fx.name in by_name:
            fx.last_actual = by_name[fx.name]["actual"]
            fx.last_passed = by_name[fx.name]["passed"]
            fx.last_run_at = stamp
    audit(s, user.id, "compliance.rule.fixtures", rec.id)
    s.commit()
    return res


@router.post("/rules/{record_id}/submit")
def submit_for_review(record_id: str, body: NoteBody, s: DB, user: Actor):
    allow(user, "maintainer")
    rec = s.get(ComplianceRuleRecord, record_id, with_for_update=True)
    if not rec:
        raise HTTPException(404, "Rule record unavailable.")
    if rec.state != "draft":
        raise HTTPException(409, "Only draft rules can be submitted for review.")
    prev = rec.state
    rec.state = "in_review"
    rec.submitted_by = user.id
    rec.review_note = body.reason
    s.add(ComplianceApproval(rule_record_id=rec.id, actor_id=user.id, action="submit_review", reason=body.reason, previous_state=prev, new_state="in_review"))
    audit(s, user.id, "compliance.rule.submit", rec.id)
    s.commit()
    return _serialize_rule(rec, s, include_details=True)


@router.post("/rules/{record_id}/decision")
def decide_rule(record_id: str, body: DecisionBody, s: DB, user: Actor):
    allow(user, "maintainer")
    rec = s.get(ComplianceRuleRecord, record_id, with_for_update=True)
    if not rec:
        raise HTTPException(404, "Rule record unavailable.")
    if rec.state != "in_review":
        raise HTTPException(409, "Submit the draft for human review before recording a decision.")
    # Enforce separation of duties: submitter/creator cannot self-approve.
    if body.decision == "approve" and user.id in {rec.submitted_by, rec.created_by} - {None}:
        raise HTTPException(409, "Separation of duties: a different authorised reviewer must approve this rule.")
    if body.decision == "approve":
        src = s.scalar(select(RegulatorySource).filter_by(code=rec.source_code))
        if not src or src.source_status != "SOURCE_VERIFIED":
            raise HTTPException(409, "Cannot approve a rule whose regulatory source is not SOURCE_VERIFIED.")
    prev = rec.state
    rec.state = "approved" if body.decision == "approve" else "rejected"
    rec.approval_status = "APPROVED" if body.decision == "approve" else "REJECTED"
    rec.reviewer_id = user.id
    rec.review_note = body.reason
    rec.decided_at = now()
    defn = deepcopy(rec.definition)
    defn["approval_status"] = rec.approval_status
    rec.definition = defn
    s.add(ComplianceApproval(rule_record_id=rec.id, actor_id=user.id, action=body.decision, reason=body.reason, previous_state=prev, new_state=rec.state))
    audit(s, user.id, f"compliance.rule.{body.decision}", rec.id)
    s.commit()
    return _serialize_rule(rec, s, include_details=True)


@router.post("/rules/{record_id}/publish")
def publish_rule(record_id: str, body: NoteBody, s: DB, user: Actor):
    allow(user, "maintainer")
    rec = s.get(ComplianceRuleRecord, record_id, with_for_update=True)
    if not rec:
        raise HTTPException(404, "Rule record unavailable.")
    if rec.state != "approved" or rec.approval_status != "APPROVED":
        raise HTTPException(409, "Only an independently APPROVED rule version may be published.")
    if (not rec.reviewer_id or rec.reviewer_id in (rec.submitted_by, rec.created_by)
            or not rec.decided_at or not (rec.review_note or "").strip()):
        raise HTTPException(409, "Independent review evidence is missing.")
    src = s.scalar(select(RegulatorySource).filter_by(code=rec.source_code).with_for_update())
    if not src or src.source_status != "SOURCE_VERIFIED":
        raise HTTPException(409, "Recheck the regulatory source before publication.")
    issue = compliance.publication_issue(
        {**rec.definition, "rule_id": rec.rule_id}, datetime.now(ZoneInfo("Asia/Kolkata")).date()
    )
    if issue:
        raise HTTPException(409, issue)
    for prev_active in s.scalars(select(ComplianceRuleRecord).filter_by(rule_id=rec.rule_id, state="published").with_for_update()):
        prev_active.state = "superseded"
        prev_active.approval_status = "SUPERSEDED"
        pd = deepcopy(prev_active.definition)
        pd["active"] = False
        pd["approval_status"] = "SUPERSEDED"
        prev_active.definition = pd
        s.add(ComplianceApproval(rule_record_id=prev_active.id, actor_id=user.id, action="supersede", reason=f"Superseded by v{rec.version}", previous_state="published", new_state="superseded"))
    prev = rec.state
    rec.state = "published"
    rec.approval_status = "ACTIVE"
    rec.published_at = now()
    defn = deepcopy(rec.definition)
    defn["active"] = True
    defn["approval_status"] = "ACTIVE"
    rec.definition = defn
    s.add(ComplianceApproval(rule_record_id=rec.id, actor_id=user.id, action="publish", reason=body.reason, previous_state=prev, new_state="published"))
    audit(s, user.id, "compliance.rule.publish", rec.id)
    s.commit()
    return _serialize_rule(rec, s, include_details=True)


@router.post("/rules/{record_id}/retire")
def retire_rule(record_id: str, body: NoteBody, s: DB, user: Actor):
    allow(user, "maintainer")
    rec = s.get(ComplianceRuleRecord, record_id, with_for_update=True)
    if not rec:
        raise HTTPException(404, "Rule record unavailable.")
    if rec.state == "retired":
        return _serialize_rule(rec, s, include_details=True)
    prev = rec.state
    rec.state = "retired"
    rec.approval_status = "SUPERSEDED"
    defn = deepcopy(rec.definition)
    defn["active"] = False
    defn["approval_status"] = "SUPERSEDED"
    rec.definition = defn
    s.add(ComplianceApproval(rule_record_id=rec.id, actor_id=user.id, action="retire", reason=body.reason, previous_state=prev, new_state="retired"))
    audit(s, user.id, "compliance.rule.retire", rec.id)
    s.commit()
    return _serialize_rule(rec, s, include_details=True)


@router.get("/rules/{record_id}/history")
def rule_history(record_id: str, s: DB, user: Actor):
    allow(user, "maintainer", "inspector")
    rec = s.get(ComplianceRuleRecord, record_id)
    if not rec:
        raise HTTPException(404, "Rule record unavailable.")
    return [
        {
            "id": ev.id,
            "actor_id": ev.actor_id,
            "action": ev.action,
            "reason": ev.reason,
            "previous_state": ev.previous_state,
            "new_state": ev.new_state,
            "created_at": ev.created_at,
        }
        for ev in s.scalars(
            select(ComplianceApproval)
            .filter_by(rule_record_id=rec.id)
            .order_by(ComplianceApproval.created_at.desc())
        )
    ]


@router.post("/sandbox/evaluate")
def sandbox_evaluate(body: SandboxRequest, s: DB, user: Actor):
    """Run isolated DRAFT REGULATORY SIMULATION without mutating any saved report."""
    allow(user, "maintainer", "inspector", "manufacturer")
    if body.analysis_id:
        a = accessible(s, user, body.analysis_id)
        if not a.snapshot:
            raise HTTPException(409, "Analysis has no completed snapshot yet.")
        fields = a.snapshot.get("fields") or []
        regions = a.snapshot.get("regions") or []
        ctx = {**(a.snapshot.get("context") or {}), **(body.context or {})}
    else:
        fields = body.fields
        regions = body.regions
        ctx = body.context

    rules_q = select(ComplianceRuleRecord).where(ComplianceRuleRecord.state.in_(["draft", "in_review", "approved", "published"]))
    if body.rule_ids:
        rules_q = rules_q.where(ComplianceRuleRecord.rule_id.in_(body.rule_ids))
    # Pick latest version per rule_id deterministically.
    latest: dict[str, ComplianceRuleRecord] = {}
    for rec in s.scalars(rules_q.order_by(ComplianceRuleRecord.rule_id, ComplianceRuleRecord.version)):
        latest[rec.rule_id] = rec
    rules = [
        {**rec.definition, "rule_id": rec.rule_id, "version": rec.version, "approval_status": rec.approval_status, "active": rec.state == "published" and rec.approval_status in ("APPROVED", "ACTIVE")}
        for rec in sorted(latest.values(), key=lambda x: x.rule_id)
    ]
    return compliance.evaluate_sandbox(rules, fields, ctx, regions, hardware=body.hardware, mode="draft_simulation")
