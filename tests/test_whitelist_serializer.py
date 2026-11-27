"""AC2 — serialized payload key set equals the whitelist exactly, and the
forbidden field names never appear anywhere in the payload (including the
nested tags list)."""

from __future__ import annotations

import json

import pytest

from resource_visibility.serializer import FORBIDDEN_FIELDS, WHITELIST
from resource_visibility.service import get_visible_item, list_visible_items

from .conftest import (
    T0, make_item, make_member_ctx, make_publisher, tag_item, make_tag,
    visitor_ctx,
)

FORBIDDEN_EDGE_NAMES = ("phone", "email", "wechat")


@pytest.fixture
def serialized_world(session, org_ids):
    pub = make_publisher(session, org_ids)
    secret_pub = make_publisher(
        session, org_ids, name="Bcole Ltd", short_name=None,
        industry="logistics", accepts_connection=False,
    )
    tag_a = make_tag(session, org_ids, "machining")
    tag_b = make_tag(session, org_ids, "coating")
    item = make_item(
        session, org_ids, pub, title="five-axis capacity",
        description="fictional supply entry",
        contact_id="contact-internal-42", staff_note="internal only",
        ai_extract={"summary": "never shown"}, review_state="approved",
        review_reason="ok", visibility="all_members",
    )
    tag_item(session, item, tag_a)
    tag_item(session, item, tag_b)
    paused_item = make_item(
        session, org_ids, secret_pub, title="paused logistics demand",
        visibility="all_members", contact_id="hidden-contact",
        staff_note="secret note",
    )
    session.commit()
    return {"item": item, "paused_item": paused_item}


def _payloads(ctx, session, org_ids):
    listing = list_visible_items(ctx, None, None, session=session, now=T0)
    payloads = list(listing["items"])
    singles = []
    for row in payloads:
        single = get_visible_item(ctx, row["id"], session=session, now=T0)
        assert single is not None
        singles.append(single)
    return payloads + singles


@pytest.mark.parametrize("tier", ("standard", "premium"))
def test_key_set_equals_whitelist_exactly(session, org_ids, serialized_world, tier):
    ctx = make_member_ctx(org_ids, tier=tier)
    payloads = _payloads(ctx, session, org_ids)
    assert payloads, "fixture must return rows to serialize"
    for payload in payloads:
        assert set(payload.keys()) == WHITELIST


def test_forbidden_fields_absent_from_payload(session, org_ids, serialized_world):
    ctx = make_member_ctx(org_ids)
    payloads = _payloads(ctx, session, org_ids)
    for payload in payloads:
        raw = json.dumps(payload, ensure_ascii=False)
        for name in FORBIDDEN_FIELDS + FORBIDDEN_EDGE_NAMES:
            assert name not in raw, f"forbidden field leaked: {name}"


def test_tags_are_names_and_publisher_fields(session, org_ids, serialized_world):
    ctx = make_member_ctx(org_ids)
    payload = get_visible_item(
        ctx, str(serialized_world["item"].id), session=session, now=T0
    )
    assert payload["tags"] == ["coating", "machining"]  # names only, sorted
    assert payload["publisher_short_name"] == "Acle"
    assert payload["publisher_industry"] == "advanced materials"
    assert payload["can_connect"] is True


def test_paused_publisher_can_connect_false(session, org_ids, serialized_world):
    ctx = make_member_ctx(org_ids)
    payload = get_visible_item(
        ctx, str(serialized_world["paused_item"].id), session=session, now=T0
    )
    assert payload["can_connect"] is False
    assert payload["publisher_short_name"] is None  # falls back, key still present
    assert set(payload.keys()) == WHITELIST
    assert payload["publisher_industry"] == "logistics"


def test_visitor_payloads_are_empty(session, org_ids, serialized_world):
    assert list_visible_items(visitor_ctx(), None, None, session=session, now=T0)[
        "items"
    ] == []
    assert get_visible_item(
        visitor_ctx(), str(serialized_world["item"].id), session=session, now=T0
    ) is None
