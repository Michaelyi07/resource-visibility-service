"""initial schema: publishers, resource_items, tags, item_tags, members

Revision ID: 0001
Revises:
Create Date: 2026-11-28
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _convention_columns() -> list[sa.Column]:
    return [
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    ]


def upgrade() -> None:
    op.create_table(
        "publishers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("short_name", sa.String(100), nullable=True),
        sa.Column("industry", sa.String(100), nullable=False),
        sa.Column("accepts_connection", sa.Boolean(), nullable=False),
        *_convention_columns(),
    )
    op.create_index("ix_publishers_org_id", "publishers", ["org_id"])
    op.create_index("ix_publishers_site_id", "publishers", ["site_id"])
    op.create_index("ix_publishers_deleted_at", "publishers", ["deleted_at"])

    op.create_table(
        "resource_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("visibility", sa.String(30), nullable=False),
        sa.Column("visible_levels", sa.JSON(), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("publisher_id", sa.Uuid(),
                  sa.ForeignKey("publishers.id"), nullable=False),
        # fields that must never be serialized (whitelist serializer guards)
        sa.Column("contact_id", sa.String(100), nullable=True),
        sa.Column("staff_note", sa.Text(), nullable=True),
        sa.Column("ai_extract", sa.JSON(), nullable=True),
        sa.Column("review_state", sa.String(30), nullable=True),
        sa.Column("review_reason", sa.Text(), nullable=True),
        *_convention_columns(),
    )
    op.create_index("ix_resource_items_org_id", "resource_items", ["org_id"])
    op.create_index("ix_resource_items_site_id", "resource_items", ["site_id"])
    op.create_index("ix_resource_items_deleted_at", "resource_items", ["deleted_at"])
    op.create_index("ix_resource_items_kind", "resource_items", ["kind"])
    op.create_index("ix_resource_items_status", "resource_items", ["status"])
    op.create_index("ix_resource_items_visibility", "resource_items", ["visibility"])
    op.create_index("ix_resource_items_publisher_id", "resource_items", ["publisher_id"])

    op.create_table(
        "tags",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(60), nullable=False),
        sa.UniqueConstraint("site_id", "name", name="uq_tags_site_name"),
        *_convention_columns(),
    )
    op.create_index("ix_tags_org_id", "tags", ["org_id"])
    op.create_index("ix_tags_site_id", "tags", ["site_id"])
    op.create_index("ix_tags_deleted_at", "tags", ["deleted_at"])
    op.create_index("ix_tags_name", "tags", ["name"])

    op.create_table(
        "item_tags",
        sa.Column("item_id", sa.Uuid(),
                  sa.ForeignKey("resource_items.id"), primary_key=True),
        sa.Column("tag_id", sa.Uuid(), sa.ForeignKey("tags.id"), primary_key=True),
    )

    op.create_table(
        "members",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("tier", sa.String(30), nullable=True),
        sa.Column("is_certified", sa.Boolean(), nullable=False),
        *_convention_columns(),
    )
    op.create_index("ix_members_org_id", "members", ["org_id"])
    op.create_index("ix_members_site_id", "members", ["site_id"])
    op.create_index("ix_members_deleted_at", "members", ["deleted_at"])
    op.create_index("ix_members_tier", "members", ["tier"])


def downgrade() -> None:
    op.drop_table("members")
    op.drop_table("item_tags")
    op.drop_table("tags")
    op.drop_table("resource_items")
    op.drop_table("publishers")
