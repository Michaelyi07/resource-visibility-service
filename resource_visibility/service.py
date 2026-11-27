"""The two service functions consumed by the mini-program resource hall.

Visibility rules (all enforced as SQL WHERE predicates — no in-memory
re-filtering):

- only rows with status in (published, connecting) and valid_until > now
  (strict: an item expiring exactly at `now` is already expired);
- visibility = all_members   -> visible to every authenticated member;
- visibility = levels        -> visible only when the member's current tier
  is contained in visible_levels (portable quote-anchored JSON-text match);
- visibility = staff_only    -> never returned;
- unauthenticated visitors get an empty result / None, before any DB access;
- soft-deleted rows (deleted_at set) are never returned;
- rows are scoped to the caller's org_id/site_id.

Fail-closed by construction: any visibility value outside {all_members,
levels} (including staff_only) falls outside the OR-predicate and is
excluded; visible_levels=[] never matches the quote-anchored LIKE.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Any, Optional

import sqlalchemy as sa
from sqlalchemy.orm import Session, selectinload

from .config import get_database_url
from .contexts import ItemFilters, MemberContext, PageRequest, utcnow
from .models import ItemTag, ResourceItem, Tag
from .serializer import serialize_item

VISIBLE_STATUSES = ("published", "connecting")

_PAGE_SIZE_MAX = 100


class _LocalSession:
    """Lazy session factory for callers that don't inject a session.

    S3-MINI should inject its own session via the `session` keyword; the
    fallback builds one from DATABASE_URL (environment only) and closes it
    after the call.
    """

    def __init__(self) -> None:
        self._engine = None

    def make(self) -> Session:
        from sqlalchemy.orm import sessionmaker

        if self._engine is None:
            self._engine = sa.create_engine(get_database_url())
        return sessionmaker(bind=self._engine, expire_on_commit=False)()

    def dispose(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None


_local = _LocalSession()


def _empty_page(page: PageRequest) -> dict[str, Any]:
    return {"items": [], "total": 0, "page": page.page, "page_size": page.page_size}


def _normalize_page(page: Optional[PageRequest]) -> PageRequest:
    page = page or PageRequest()
    p = max(1, int(page.page))
    s = min(max(1, int(page.page_size)), _PAGE_SIZE_MAX)
    return PageRequest(page=p, page_size=s)


_TIER_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_\-]*$")


def _visibility_predicate(member_ctx: MemberContext):
    """SQL-level visibility predicate (fail-closed)."""
    all_members = ResourceItem.visibility == "all_members"
    if member_ctx.tier:
        # Tier slugs are server-controlled; a slug outside the strict charset
        # (quotes, wildcards, whitespace, ...) matches nothing (fail-closed).
        if not _TIER_SLUG_RE.fullmatch(member_ctx.tier):
            return sa.false()
        # Quote-anchored LIKE over the JSON text: '"premium"' matches the
        # exact array element and cannot match '"premium_plus"'. Wildcard
        # characters in the tier slug are escaped so a tier like "pre%"
        # cannot widen the match (fail-closed). The pattern itself is a bound
        # parameter; escaping only preserves literal wildcard semantics.
        escaped = (
            member_ctx.tier.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        )
        levels = sa.and_(
            ResourceItem.visibility == "levels",
            sa.cast(ResourceItem.visible_levels, sa.String).like(
                f'%"{escaped}"%', escape="\\"
            ),
        )
        return sa.or_(all_members, levels)
    # authenticated but no tier: only all_members, everything else excluded
    return all_members


def _base_predicates(member_ctx: MemberContext, now: datetime):
    return [
        ResourceItem.deleted_at.is_(None),
        ResourceItem.org_id == member_ctx.org_id,
        ResourceItem.site_id == member_ctx.site_id,
        ResourceItem.status.in_(VISIBLE_STATUSES),
        ResourceItem.valid_until > now,
        _visibility_predicate(member_ctx),
    ]


def _filter_predicates(filters: Optional[ItemFilters]):
    filters = filters or ItemFilters()
    preds = []
    if filters.kind:
        preds.append(ResourceItem.kind == filters.kind)
    if filters.industry:
        preds.append(ResourceItem.publisher.has(industry=filters.industry))
    if filters.tag:
        # semi-join via EXISTS-style IN subquery (portable, used for count too)
        preds.append(
            ResourceItem.id.in_(
                sa.select(ItemTag.item_id).join(Tag, ItemTag.tag_id == Tag.id).where(
                    Tag.name == filters.tag
                )
            )
        )
    return preds


def _serialize_rows(rows) -> list[dict[str, Any]]:
    return [serialize_item(item, item.publisher) for item in rows]


def list_visible_items(
    member_ctx: MemberContext,
    filters: Optional[ItemFilters] = None,
    page: Optional[PageRequest] = None,
    *,
    session: Optional[Session] = None,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    """Member-side listing for the resource hall.

    Returns {"items": [whitelisted dicts], "total": int, "page": int,
    "page_size": int}. Unauthenticated visitors always get an empty page.
    """
    page = _normalize_page(page)
    if not member_ctx.authenticated:
        return _empty_page(page)

    now = now or utcnow()
    own_session = session is None
    sess = session or _local.make()
    try:
        predicates = _base_predicates(member_ctx, now) + _filter_predicates(filters)

        total = sess.scalar(
            sa.select(sa.func.count())
            .select_from(ResourceItem)
            .where(*predicates)
        )

        rows = (
            sess.execute(
                sa.select(ResourceItem)
                .options(selectinload(ResourceItem.tags), selectinload(ResourceItem.publisher))
                .where(*predicates)
                .order_by(ResourceItem.published_at.desc().nullslast(), ResourceItem.id)
                .limit(page.page_size)
                .offset((page.page - 1) * page.page_size)
            )
            .scalars()
            .all()
        )
        return {
            "items": _serialize_rows(rows),
            "total": int(total or 0),
            "page": page.page,
            "page_size": page.page_size,
        }
    finally:
        if own_session:
            sess.close()


def get_visible_item(
    member_ctx: MemberContext,
    id: uuid.UUID | str,
    *,
    session: Optional[Session] = None,
    now: Optional[datetime] = None,
) -> Optional[dict[str, Any]]:
    """Single-item fetch under the same visibility contract.

    Returns None for: unauthenticated visitor, nonexistent id, and any item
    that list_visible_items would not return (no existence leak: the same
    WHERE predicates apply, so an invisible id is indistinguishable from a
    missing one).
    """
    if not member_ctx.authenticated:
        return None
    item_id = id if isinstance(id, uuid.UUID) else uuid.UUID(str(id))

    now = now or utcnow()
    own_session = session is None
    sess = session or _local.make()
    try:
        predicates = _base_predicates(member_ctx, now)
        row = (
            sess.execute(
                sa.select(ResourceItem)
                .options(selectinload(ResourceItem.tags), selectinload(ResourceItem.publisher))
                .where(ResourceItem.id == item_id, *predicates)
            )
            .scalars()
            .first()
        )
        return serialize_item(row, row.publisher) if row is not None else None
    finally:
        if own_session:
            sess.close()
