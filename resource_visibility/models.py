"""SQLAlchemy 2 ORM models.

Conventions (project-wide): UUID pk, org_id/site_id, created_at/created_by/
updated_at/deleted_at (soft delete). Amounts would be integer cents (none in
this ticket). Forbidden-by-design fields (contact_id, staff_note, ai_extract,
review_state, review_reason) exist on the row model so the whitelist
serializer is the only path to the outside world — tests assert they can
never leak.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import JSON, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class ConventionsMixin:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, onupdate=_now
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )


class Publisher(ConventionsMixin, Base):
    """Publishing member enterprise."""

    __tablename__ = "publishers"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    short_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    industry: Mapped[str] = mapped_column(String(100), nullable=False)
    # False when the publisher paused incoming connections -> can_connect=False
    accepts_connection: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    items: Mapped[list["ResourceItem"]] = relationship(back_populates="publisher")


class ResourceItem(ConventionsMixin, Base):
    """Supply/demand entry shown in the mini-program resource hall."""

    __tablename__ = "resource_items"

    kind: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # draft -> published -> connecting (draft is never member-visible)
    status: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    # all_members | levels | staff_only
    visibility: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    # membership level slugs; only meaningful when visibility == "levels";
    # empty list behaves as staff_only (fail-closed)
    visible_levels: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    publisher_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("publishers.id"), nullable=False, index=True
    )

    # ---- fields that must NEVER be serialized (whitelist guards these) ----
    contact_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    staff_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_extract: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    review_state: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    review_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    publisher: Mapped["Publisher"] = relationship(back_populates="items")
    tags: Mapped[list["Tag"]] = relationship(
        secondary="item_tags", lazy="selectin", order_by="Tag.name"
    )


class Tag(ConventionsMixin, Base):
    __tablename__ = "tags"
    __table_args__ = (UniqueConstraint("site_id", "name", name="uq_tags_site_name"),)

    name: Mapped[str] = mapped_column(String(60), nullable=False, index=True)


class ItemTag(Base):
    __tablename__ = "item_tags"

    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("resource_items.id"), primary_key=True
    )
    tag_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tags.id"), primary_key=True)


class Member(ConventionsMixin, Base):
    """Member enterprise side (S2-CRM object; stub fixture here)."""

    __tablename__ = "members"

    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    tier: Mapped[Optional[str]] = mapped_column(String(30), nullable=True, index=True)
    is_certified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
