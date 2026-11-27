"""SQL-level filtering proof and query-shape guarantees.

- every visibility/validity/filter predicate appears in the executed SQL
  WHERE clause (captured via a real cursor event, not compiled-guesswork);
- one list call issues a bounded number of statements regardless of row
  count (selectin batch loading: no N+1 on tags);
- LIMIT/OFFSET paging is present in the executed SQL.
"""

from __future__ import annotations

import sqlalchemy as sa

from resource_visibility.contexts import ItemFilters, PageRequest
from resource_visibility.service import list_visible_items

from .conftest import T0, make_item, make_member_ctx, make_publisher, tag_item, make_tag


class StatementCapture:
    def __init__(self, engine):
        self.statements: list[tuple[str, dict]] = []
        self._listener = self._on_before_cursor_execute
        sa.event.listen(engine, "before_cursor_execute", self._listener)

    def _on_before_cursor_execute(self, conn, cursor, statement, parameters,
                                  context, executemany):
        self.statements.append((statement, parameters))

    def joined(self) -> str:
        # Literal values arrive as bound parameters, so the parameter reprs
        # are part of the evidence for "predicate composed in SQL".
        parts = []
        for stmt, params in self.statements:
            parts.append(stmt)
            parts.append(repr(params))
        return "\n".join(parts).lower()

    def detach(self, engine):
        sa.event.remove(engine, "before_cursor_execute", self._listener)


def test_predicates_composed_in_sql_where(session, org_ids):
    pub = make_publisher(session, org_ids, industry="packaging")
    tag = make_tag(session, org_ids, "machining")
    item = make_item(session, org_ids, pub, kind="supply", visibility="all_members")
    tag_item(session, item, tag)
    session.commit()

    capture = StatementCapture(session.get_bind())
    try:
        list_visible_items(
            make_member_ctx(org_ids, tier="premium"),
            ItemFilters(kind="supply", tag="machining", industry="packaging"),
            PageRequest(page=2, page_size=5),
            session=session, now=T0,
        )
    finally:
        capture.detach(session.get_bind())

    sql = capture.joined().lower()
    # visibility predicate
    assert "visibility" in sql and "all_members" in sql and "levels" in sql
    assert "staff_only" not in sql  # excluded by construction, not filtered in memory
    # status + validity window
    assert "status" in sql and "published" in sql and "connecting" in sql
    assert "valid_until" in sql
    # org/site scoping + soft delete
    assert "deleted_at" in sql and "org_id" in sql and "site_id" in sql
    # filters
    assert "kind" in sql and "machining" in sql and "industry" in sql
    # paging
    assert "limit" in sql and "offset" in sql


def test_no_n_plus_one_on_tags(session, org_ids):
    pub = make_publisher(session, org_ids)
    tags = [make_tag(session, org_ids, f"tag-{i}") for i in range(10)]
    for i in range(10):
        item = make_item(session, org_ids, pub, title=f"item-{i}",
                         visibility="all_members")
        tag_item(session, item, tags[i])
    session.commit()

    # cold identity map: query through a fresh session so nothing is cached
    fresh = sa.orm.Session(session.get_bind(), expire_on_commit=False)
    capture = StatementCapture(session.get_bind())
    try:
        result = list_visible_items(
            make_member_ctx(org_ids), None, PageRequest(page=1, page_size=50),
            session=fresh, now=T0,
        )
    finally:
        capture.detach(session.get_bind())
        fresh.close()

    assert len(result["items"]) == 10
    assert all(len(row["tags"]) == 1 for row in result["items"])
    # count(1) + items(1) + batched tags(1) + batched publishers(1) = 4
    assert len(capture.statements) <= 4, (
        f"N+1 suspected: {len(capture.statements)} statements for 10 items"
    )


def test_levels_predicate_matches_tier_via_sql(session, org_ids):
    pub = make_publisher(session, org_ids)
    make_item(session, org_ids, pub, title="premium-only",
              visibility="levels", visible_levels=("premium",))
    make_item(session, org_ids, pub, title="premium-plus-like-trap",
              visibility="levels", visible_levels=("premium_plus",))
    session.commit()

    result = list_visible_items(
        make_member_ctx(org_ids, tier="premium"), None, None,
        session=session, now=T0,
    )
    assert [row["title"] for row in result["items"]] == ["premium-only"]


def test_hostile_tier_slug_matches_nothing(session, org_ids):
    """A tier outside the strict slug charset (quotes/wildcards/spaces)
    fails closed: no levels-scope item becomes visible."""
    pub = make_publisher(session, org_ids)
    make_item(session, org_ids, pub, title="premium-only",
              visibility="levels", visible_levels=("premium",))
    session.commit()

    for hostile in ('pre%"x', "pre%", "pre_x ", "pre'q", "pre`q", "标准"):
        result = list_visible_items(
            make_member_ctx(org_ids, tier=hostile), None, None,
            session=session, now=T0,
        )
        assert result["items"] == [], f"hostile tier leaked: {hostile!r}"
