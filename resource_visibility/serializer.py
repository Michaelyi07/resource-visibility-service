"""Whitelist serializer.

The whitelist constant is the single source of truth for the response shape:
the serialized dict contains exactly WHITELIST keys — never more (forbidden
fields are structurally impossible to leak) and never fewer.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

# Ordered for stable key layout; membership test uses the frozenset.
WHITELIST_ORDER = (
    "id",
    "kind",
    "title",
    "description",
    "tags",
    "publisher_short_name",
    "publisher_industry",
    "valid_until",
    "published_at",
    "can_connect",
)
WHITELIST = frozenset(WHITELIST_ORDER)

# Field names that must never appear in any serialized payload.
FORBIDDEN_FIELDS = (
    "contact_id",
    "phone",
    "email",
    "wechat",
    "staff_note",
    "ai_extract",
    "review_state",
    "review_reason",
)


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value is not None else None


def serialize_item(item, publisher) -> dict[str, Any]:
    """Serialize a ResourceItem to the whitelist shape.

    - tags: tag NAMES only (plain strings), from the selectin-loaded relation.
    - publisher_short_name may be None when the publisher set no short name
      (industry is always present) — the KEY SET stays exactly WHITELIST.
    - can_connect mirrors the publisher's accepts_connection toggle: False
      while the publisher paused incoming connections.
    """
    if publisher is None:
        publisher = item.publisher
    payload: dict[str, Any] = {
        "id": str(item.id),
        "kind": item.kind,
        "title": item.title,
        "description": item.description,
        "tags": [t.name for t in item.tags],
        "publisher_short_name": publisher.short_name,
        "publisher_industry": publisher.industry,
        "valid_until": _iso(item.valid_until),
        "published_at": _iso(item.published_at),
        "can_connect": bool(publisher.accepts_connection),
    }
    if set(payload.keys()) != WHITELIST:
        raise RuntimeError("serialized payload key set deviates from the whitelist")
    return payload
