"""AC1 — visibility matrix: 3 visibility scopes x 3 member principals.

Cells assert the exact expected item-id set per (visibility, principal)
combination. Edges: visible_levels=[] behaves as staff_only (fail-closed);
an authenticated member without a tier sees all_members only.
"""

from __future__ import annotations

import uuid

import pytest

from resource_visibility.contexts import ItemFilters
from resource_visibility.service import list_visible_items

from .conftest import T0, make_item, make_member_ctx, make_publisher, tag_item, make_tag, visitor_ctx

VISIBILITIES = ("all_members", "levels", "staff_only")
PRINCIPALS = ("visitor", "standard", "premium")


@pytest.fixture
def matrix_world(session, org_ids):
    """One published item per visibility value, each with a distinct tag."""
    pub = make_publisher(session, org_ids)
    items = {}
    for vis in VISIBILITIES:
        tag = make_tag(session, org_ids, f"tag-{vis}")
        item = make_item(
            session, org_ids, pub, title=f"item-{vis}", visibility=vis,
            visible_levels=("premium",) if vis == "levels" else (),
        )
        tag_item(session, item, tag)
        items[vis] = item
    session.commit()
    return items


def _principal_ctx(org_ids, principal):
    if principal == "visitor":
        return visitor_ctx()
    return make_member_ctx(org_ids, tier=principal)


def _expected_ids(items, visibility, principal):
    if principal == "visitor":
        return set()
    if visibility == "all_members":
        return {items["all_members"].id}
    if visibility == "levels":
        # standard is not in visible_levels=["premium"]; premium is
        return {items["levels"].id} if principal == "premium" else set()
    return set()  # staff_only never returned


@pytest.mark.parametrize("visibility", VISIBILITIES)
@pytest.mark.parametrize("principal", PRINCIPALS)
def test_visibility_matrix(session, org_ids, matrix_world, visibility, principal):
    ctx = _principal_ctx(org_ids, principal)
    result = list_visible_items(
        ctx, ItemFilters(tag=f"tag-{visibility}"), None, session=session, now=T0
    )
    got_ids = {uuid.UUID(row["id"]) for row in result["items"]}
    assert got_ids == _expected_ids(matrix_world, visibility, principal), (
        f"{visibility} x {principal}: got {got_ids}"
    )


def test_edge_empty_visible_levels_behaves_as_staff_only(session, org_ids):
    pub = make_publisher(session, org_ids)
    make_item(session, org_ids, pub, visibility="levels", visible_levels=[])
    session.commit()

    result = list_visible_items(
        make_member_ctx(org_ids, tier="premium"), None, None,
        session=session, now=T0,
    )
    assert result["items"] == []  # fail-closed: empty level list hides the item


def test_edge_authenticated_member_without_tier(session, org_ids):
    pub = make_publisher(session, org_ids)
    item_all = make_item(session, org_ids, pub, visibility="all_members")
    make_item(session, org_ids, pub, visibility="levels", visible_levels=("premium",))
    session.commit()

    ctx = make_member_ctx(org_ids, tier=None)
    result = list_visible_items(ctx, None, None, session=session, now=T0)
    assert [row["id"] for row in result["items"]] == [str(item_all.id)]


def test_edge_draft_status_never_visible(session, org_ids):
    pub = make_publisher(session, org_ids)
    make_item(session, org_ids, pub, status="draft", visibility="all_members")
    session.commit()
    result = list_visible_items(
        make_member_ctx(org_ids), None, None, session=session, now=T0
    )
    assert result["items"] == []


def test_edge_wrong_org_sees_nothing(session, org_ids, matrix_world):
    from .conftest import wrong_org_ctx

    result = list_visible_items(
        wrong_org_ctx(), None, None, session=session, now=T0
    )
    assert result["items"] == []
    assert result["total"] == 0
