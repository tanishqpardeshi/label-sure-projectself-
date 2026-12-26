"""Add Phase 5 regulatory frameworks, sources, rule records, fixtures, and approvals.

Revision ID: a9f3e2c1b4d8
Revises: 755cb25bbd57
Create Date: 2026-12-25 06:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a9f3e2c1b4d8"
down_revision: str | None = "755cb25bbd57"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "regulatory_frameworks",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("authority", sa.String(), nullable=False),
        sa.Column("jurisdiction", sa.String(), nullable=False),
        sa.Column("official_url", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_table(
        "regulatory_sources",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("framework_code", sa.String(), nullable=False),
        sa.Column("topic", sa.String(), nullable=False),
        sa.Column("clause", sa.String(), nullable=False),
        sa.Column("official_url", sa.String(), nullable=False),
        sa.Column("gazette_ref", sa.String(), nullable=False),
        sa.Column("amendment_ref", sa.String(), nullable=False),
        sa.Column("publication_date", sa.String(), nullable=False),
        sa.Column("effective_from", sa.String(), nullable=False),
        sa.Column("effective_to", sa.String(), nullable=False),
        sa.Column("source_status", sa.String(), nullable=False),
        sa.Column("implementation_status", sa.String(), nullable=False),
        sa.Column("approval_status", sa.String(), nullable=False),
        sa.Column("meta", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["framework_code"], ["regulatory_frameworks.code"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_regulatory_sources_framework_code", "regulatory_sources", ["framework_code"], unique=False)
    op.create_table(
        "compliance_rule_records",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("rule_id", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("framework_code", sa.String(), nullable=False),
        sa.Column("source_code", sa.String(), nullable=False),
        sa.Column("operator", sa.String(), nullable=False),
        sa.Column("severity", sa.String(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("approval_status", sa.String(), nullable=False),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("applicability", sa.JSON(), nullable=False),
        sa.Column("exemptions", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("submitted_by", sa.String(), nullable=True),
        sa.Column("reviewer_id", sa.String(), nullable=True),
        sa.Column("review_note", sa.String(), nullable=False),
        sa.Column("decided_at", sa.String(), nullable=False),
        sa.Column("published_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["framework_code"], ["regulatory_frameworks.code"]),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["source_code"], ["regulatory_sources.code"]),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_compliance_rule_records_framework_code", "compliance_rule_records", ["framework_code"], unique=False)
    op.create_index("ix_compliance_rule_records_rule_id", "compliance_rule_records", ["rule_id"], unique=False)
    op.create_index("ix_compliance_rule_records_state", "compliance_rule_records", ["state"], unique=False)
    op.create_index("ix_compliance_rule_ver", "compliance_rule_records", ["rule_id", "version"], unique=True)
    op.create_table(
        "rule_test_fixtures",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("rule_record_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("input_payload", sa.JSON(), nullable=False),
        sa.Column("context", sa.JSON(), nullable=False),
        sa.Column("expected_outcome", sa.String(), nullable=False),
        sa.Column("last_actual", sa.String(), nullable=False),
        sa.Column("last_passed", sa.Boolean(), nullable=True),
        sa.Column("last_run_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["rule_record_id"], ["compliance_rule_records.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_rule_test_fixtures_rule_record_id", "rule_test_fixtures", ["rule_record_id"], unique=False)
    op.create_table(
        "compliance_approvals",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("rule_record_id", sa.String(), nullable=False),
        sa.Column("actor_id", sa.String(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("previous_state", sa.String(), nullable=False),
        sa.Column("new_state", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["rule_record_id"], ["compliance_rule_records.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_compliance_approvals_rule_record_id", "compliance_approvals", ["rule_record_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_compliance_approvals_rule_record_id", table_name="compliance_approvals")
    op.drop_table("compliance_approvals")
    op.drop_index("ix_rule_test_fixtures_rule_record_id", table_name="rule_test_fixtures")
    op.drop_table("rule_test_fixtures")
    op.drop_index("ix_compliance_rule_ver", table_name="compliance_rule_records")
    op.drop_index("ix_compliance_rule_records_state", table_name="compliance_rule_records")
    op.drop_index("ix_compliance_rule_records_rule_id", table_name="compliance_rule_records")
    op.drop_index("ix_compliance_rule_records_framework_code", table_name="compliance_rule_records")
    op.drop_table("compliance_rule_records")
    op.drop_index("ix_regulatory_sources_framework_code", table_name="regulatory_sources")
    op.drop_table("regulatory_sources")
    op.drop_table("regulatory_frameworks")
