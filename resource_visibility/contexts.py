"""Call-side context objects (built by S2-IAM integration; see README)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass(frozen=True)
class MemberContext:
    """Principal for a query.

    authenticated=False means unauthenticated visitor: every query returns
    an empty result / None (fail-closed, enforced before any DB access).
    tier is the member's current membership level slug (e.g. "standard",
    "premium"); None on an authenticated member means "levels"-scope items
    never match (fail-closed).
    """

    authenticated: bool = False
    member_id: Optional[uuid.UUID] = None
    tier: Optional[str] = None
    org_id: Optional[uuid.UUID] = None
    site_id: Optional[uuid.UUID] = None


VISITOR = MemberContext()  # unauthenticated visitor principal


@dataclass(frozen=True)
class ItemFilters:
    """Optional narrowing filters; all applied inside the SQL WHERE clause."""

    kind: Optional[str] = None
    tag: Optional[str] = None
    industry: Optional[str] = None


@dataclass(frozen=True)
class PageRequest:
    page: int = 1
    page_size: int = 20


def utcnow() -> datetime:
    """Injectable clock default (tests pass their own `now`)."""
    return datetime.now(timezone.utc)
