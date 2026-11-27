"""get_visible_item contract: same visibility predicates as the listing; an
invisible id (staff_only / expired / wrong scope) is indistinguishable from a
nonexistent id — both return None without leaking existence."""

from __future__ import annotations

import uuid

import pytest

from resource_visibility.service import get_visible_item

from .conftest import T0, make_item, make_member_ctx, make_publisher


def test_returns_whitelisted_dict_for_visible_item(session, org_ids):
    pub = make_publisher(session, org_ids)
    item = make_item(session, org_ids, pub, title="visible one")
    session.commit()

    payload = get_visible_item(
        make_member_ctx(org_ids), str(item.id), session=session, now=T0
    )
    assert payload is not None
    assert payload["title"] == "visible one"


def test_invisible_ids_return_none(session, org_ids):
    pub = make_publisher(session, org_ids)
    staff_item = make_item(session, org_ids, pub, visibility="staff_only")
    draft_item = make_item(session, org_ids, pub, status="draft")
    session.commit()

    ctx = make_member_ctx(org_ids)
    for hidden in (staff_item, draft_item):
        assert get_visible_item(ctx, hidden.id, session=session, now=T0) is None
    assert get_visible_item(ctx, uuid.uuid4(), session=session, now=T0) is None


def test_accepts_str_and_uuid_args(session, org_ids):
    pub = make_publisher(session, org_ids)
    item = make_item(session, org_ids, pub)
    session.commit()

    ctx = make_member_ctx(org_ids)
    assert get_visible_item(ctx, item.id, session=session, now=T0) is not None
    assert get_visible_item(ctx, str(item.id), session=session, now=T0) is not None
    with pytest.raises(ValueError):
        get_visible_item(ctx, "not-a-uuid", session=session, now=T0)
