"""AC4 — expired items and unauthenticated visitors return empty.

Boundary: an item whose valid_until equals `now` is already expired
(valid_until > now is strict). Also covers soft-deleted rows.
"""

from __future__ import annotations

from datetime import timedelta

from resource_visibility.contexts import PageRequest
from resource_visibility.service import get_visible_item, list_visible_items

from .conftest import T0, make_item, make_member_ctx, make_publisher, visitor_ctx


def test_expired_items_excluded(session, org_ids):
    pub = make_publisher(session, org_ids)
    make_item(session, org_ids, pub, title="live",
              valid_until=T0 + timedelta(days=1))
    make_item(session, org_ids, pub, title="expired",
              valid_until=T0 - timedelta(days=1))
    session.commit()

    result = list_visible_items(
        make_member_ctx(org_ids), None, None, session=session, now=T0
    )
    assert [row["title"] for row in result["items"]] == ["live"]


def test_boundary_valid_until_exactly_now_is_expired(session, org_ids):
    pub = make_publisher(session, org_ids)
    make_item(session, org_ids, pub, title="edge", valid_until=T0)
    session.commit()

    ctx = make_member_ctx(org_ids)
    at_now = list_visible_items(ctx, None, None, session=session, now=T0)
    assert at_now["items"] == []  # strict `>`: expiring exactly at now = expired

    just_before = list_visible_items(
        ctx, None, None, session=session, now=T0 - timedelta(microseconds=1)
    )
    assert [row["title"] for row in just_before["items"]] == ["edge"]


def test_unauthenticated_visitor_gets_empty_everywhere(session, org_ids):
    pub = make_publisher(session, org_ids)
    item = make_item(session, org_ids, pub, visibility="all_members")
    session.commit()

    ctx = visitor_ctx()
    listing = list_visible_items(ctx, None, PageRequest(), session=session, now=T0)
    assert listing["items"] == []
    assert listing["total"] == 0
    assert get_visible_item(ctx, item.id, session=session, now=T0) is None


def test_soft_deleted_row_excluded(session, org_ids):
    pub = make_publisher(session, org_ids)
    make_item(session, org_ids, pub, title="tombstone",
              deleted_at=T0 - timedelta(hours=1))
    make_item(session, org_ids, pub, title="alive")
    session.commit()

    result = list_visible_items(
        make_member_ctx(org_ids), None, None, session=session, now=T0
    )
    assert [row["title"] for row in result["items"]] == ["alive"]


def test_paging_is_sql_level_limit_offset(session, org_ids):
    pub = make_publisher(session, org_ids)
    for i in range(5):
        make_item(session, org_ids, pub, title=f"p{i}",
                  published_at=T0.replace(minute=i))
    session.commit()

    ctx = make_member_ctx(org_ids)
    page1 = list_visible_items(ctx, None, PageRequest(page=1, page_size=2),
                               session=session, now=T0)
    page2 = list_visible_items(ctx, None, PageRequest(page=2, page_size=2),
                               session=session, now=T0)
    assert page1["total"] == 5
    assert len(page1["items"]) == 2 and len(page2["items"]) == 2
    titles = [r["title"] for r in page1["items"]] + [r["title"] for r in page2["items"]]
    assert titles == ["p4", "p3", "p2", "p1"]  # newest first, no overlap
