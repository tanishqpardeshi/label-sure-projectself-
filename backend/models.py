"""Relational identities and immutable evidence snapshots. All times are UTC."""

import secrets
from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, Index, Integer, String, text
from sqlalchemy import Column as C
from sqlalchemy import ForeignKey as FK
from sqlalchemy.orm import declarative_base

Base = declarative_base()


def uid():
    return secrets.token_hex(12)


def now():
    return datetime.now(UTC).isoformat(timespec="microseconds")


class Row:
    id = C(String, primary_key=True, default=uid)
    created_at = C(String, nullable=False, default=now)


class User(Row, Base):
    __tablename__ = "users"
    email = C(String, unique=True, nullable=False)
    name = C(String, nullable=False)
    role = C(String, nullable=False)
    password_hash = C(String)
    active = C(Boolean, nullable=False, default=True)
    prefs = C(
        JSON,
        nullable=False,
        default=lambda: dict.fromkeys(["assignment", "batch", "review", "rules"], True),
    )
    external_id = C(String, unique=True)


class LoginSession(Row, Base):
    __tablename__ = "sessions"
    user_id = C(FK("users.id", ondelete="CASCADE"), nullable=False)
    expires_at = C(String, nullable=False)


class RuleSetVersion(Base):
    __tablename__ = "rule_sets"
    version = C(Integer, primary_key=True, autoincrement=False)
    created_at = C(String, nullable=False, default=now)
    state = C(String, nullable=False)
    pack = C(JSON, nullable=False)
    reviewer = C(String, default="")
    reviewer_id = C(FK("users.id"))
    reviewer_note = C(String, default="")
    published_at = C(String, default="")
    __table_args__ = (
        Index(
            "one_active",
            "state",
            unique=True,
            sqlite_where=text("state='published'"),
            postgresql_where=text("state='published'"),
        ),
    )


class RuleDefinition(Row, Base):
    __tablename__ = "rule_definitions"
    version = C(FK("rule_sets.version"), nullable=False)
    code = C(String, nullable=False)
    data = C(JSON, nullable=False)


class Analysis(Row, Base):
    __tablename__ = "analyses"
    owner_id = C(FK("users.id"), nullable=False, index=True)
    assigned_id = C(FK("users.id"), index=True)
    kind = C(String, nullable=False, default="standard")
    name = C(String, nullable=False)
    context = C(JSON, nullable=False)
    updated_at = C(String, nullable=False, default=now, onupdate=now)
    status = C(String, nullable=False, default="draft", index=True)
    stage = C(String, nullable=False, default="Waiting for images")
    error = C(String, nullable=False, default="")
    version = C(FK("rule_sets.version"))
    outcome = C(String, nullable=False, default="")
    needs_review = C(Boolean, nullable=False, default=False)
    parent_id = C(FK("analyses.id", ondelete="SET NULL"))
    snapshot = C(JSON)
    attempts = C(Integer, nullable=False, default=0)
    lease = C(String)
    job_key = C(String, unique=True)


class ImageAsset(Row, Base):
    __tablename__ = "image_assets"
    analysis_id = C(FK("analyses.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = C(String, nullable=False)
    panel = C(String, nullable=False)
    size_bytes = C(Integer, nullable=False)
    media_type = C(String, nullable=False)
    info = C(JSON, nullable=False)
    status = C(String, nullable=False, default="ready")
    storage_key = C(String, nullable=False)


class OCRResult(Row, Base):
    __tablename__ = "ocr_results"
    image_id = C(FK("image_assets.id", ondelete="CASCADE"), nullable=False, unique=True)
    data = C(JSON, nullable=False)


class EvidenceRegion(Row, Base):
    __tablename__ = "evidence_regions"
    image_id = C(FK("image_assets.id", ondelete="CASCADE"), nullable=False)
    data = C(JSON, nullable=False)


class Output(Row):
    analysis_id = C(FK("analyses.id", ondelete="CASCADE"), nullable=False, index=True)
    data = C(JSON, nullable=False)


class ExtractedField(Output, Base):
    __tablename__ = "extracted_fields"


class RuleResult(Output, Base):
    __tablename__ = "rule_results"
    version = C(FK("rule_sets.version"), nullable=False)


class Report(Row, Base):
    __tablename__ = "reports"
    analysis_id = C(FK("analyses.id", ondelete="CASCADE"), nullable=False, unique=True)
    digest = C(String, nullable=False)
    export_ref = C(String, nullable=False)


class ReviewFlag(Output, Base):
    __tablename__ = "review_flags"
    actor_id = C(FK("users.id"), nullable=False)
    status = C(String, nullable=False, default="open")
    reviewer_id = C(FK("users.id"))
    decided_at = C(String)
    revision_id = C(FK("analyses.id", ondelete="SET NULL"))


class Record(Row, Base):
    __tablename__ = "records"
    owner_id = C(FK("users.id"), nullable=False, index=True)
    kind = C(String, nullable=False, index=True)
    analysis_id = C(FK("analyses.id", ondelete="CASCADE"), index=True)
    data = C(JSON, nullable=False)
    unique_key = C(String, unique=True)


class AuditEvent(Row, Base):
    __tablename__ = "audit_events"
    actor_id = C(FK("users.id"))
    action = C(String, nullable=False)
    target_id = C(String, nullable=False)
    outcome = C(String, nullable=False, default="success")


class Heartbeat(Base):
    __tablename__ = "heartbeat"
    id = C(String, primary_key=True)
    updated_at = C(String, nullable=False, default=now)


class RegulatoryFramework(Row, Base):
    __tablename__ = "regulatory_frameworks"
    code = C(String, unique=True, nullable=False)
    name = C(String, nullable=False)
    authority = C(String, nullable=False)
    jurisdiction = C(String, nullable=False, default="IN")
    official_url = C(String, nullable=False, default="")


class RegulatorySource(Row, Base):
    __tablename__ = "regulatory_sources"
    code = C(String, unique=True, nullable=False)
    framework_code = C(FK("regulatory_frameworks.code"), nullable=False, index=True)
    topic = C(String, nullable=False)
    clause = C(String, nullable=False)
    official_url = C(String, nullable=False, default="")
    gazette_ref = C(String, nullable=False, default="")
    amendment_ref = C(String, nullable=False, default="")
    publication_date = C(String, nullable=False, default="")
    effective_from = C(String, nullable=False, default="")
    effective_to = C(String, nullable=False, default="")
    source_status = C(String, nullable=False, default="SOURCE_PENDING")
    implementation_status = C(String, nullable=False, default="IMPLEMENTED_DRAFT")
    approval_status = C(String, nullable=False, default="PENDING_HUMAN_REVIEW")
    meta = C(JSON, nullable=False, default=dict)


class ComplianceRuleRecord(Row, Base):
    __tablename__ = "compliance_rule_records"
    rule_id = C(String, nullable=False, index=True)
    version = C(Integer, nullable=False, default=1)
    title = C(String, nullable=False)
    framework_code = C(FK("regulatory_frameworks.code"), nullable=False, index=True)
    source_code = C(FK("regulatory_sources.code"), nullable=False)
    operator = C(String, nullable=False)
    severity = C(String, nullable=False, default="advisory")
    state = C(String, nullable=False, default="draft", index=True)
    approval_status = C(String, nullable=False, default="PENDING_HUMAN_REVIEW")
    definition = C(JSON, nullable=False)
    applicability = C(JSON, nullable=False)
    exemptions = C(JSON, nullable=False, default=list)
    created_by = C(FK("users.id"))
    submitted_by = C(FK("users.id"))
    reviewer_id = C(FK("users.id"))
    review_note = C(String, nullable=False, default="")
    decided_at = C(String, nullable=False, default="")
    published_at = C(String, nullable=False, default="")
    __table_args__ = (
        Index("ix_compliance_rule_ver", "rule_id", "version", unique=True),
    )


class RuleTestFixture(Row, Base):
    __tablename__ = "rule_test_fixtures"
    rule_record_id = C(FK("compliance_rule_records.id", ondelete="CASCADE"), nullable=False, index=True)
    name = C(String, nullable=False)
    input_payload = C(JSON, nullable=False)
    context = C(JSON, nullable=False)
    expected_outcome = C(String, nullable=False)
    last_actual = C(String, nullable=False, default="")
    last_passed = C(Boolean)
    last_run_at = C(String, nullable=False, default="")


class ComplianceApproval(Row, Base):
    __tablename__ = "compliance_approvals"
    rule_record_id = C(FK("compliance_rule_records.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_id = C(FK("users.id"), nullable=False)
    action = C(String, nullable=False)
    reason = C(String, nullable=False, default="")
    previous_state = C(String, nullable=False, default="")
    new_state = C(String, nullable=False, default="")

