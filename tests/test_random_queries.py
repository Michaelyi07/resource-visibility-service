"""AC3 — 200 seeded random fictional queries: zero staff_only occurrences.

The random generator draws principals, filter combinations and pages from a
fixed seed (1996) so every run is reproducible. staff_only rows exist in the
fixture, so the test can genuinely fail.
"""

from __future__ import annotations

import json
import random
import uuid
from datetime import datetime, timezone

from resource_visibility.contexts import ItemFilters, PageRequest
from resource_visibility.service import list_visible_items

from .conftest import (
    T0, make_item, make_member_ctx, make_publisher, tag_item, make_tag,
    visitor_ctx,
)

QUERY_COUNT = 200
SEED = 1996

KINDS = ("supply", "demand")
TAGS = ("machining", "molding", "packaging")
INDUSTRIES = ("advanced materials", "packaging", "logistics")


def _random_world(session, org_ids, rng):
    pub = make_publisher(session, org_ids, accepts_connection=rng.choice([True, False]))
    staff_only_ids = set()
    created_tag_names = set()
    for i in range(12):
        kind = rng.choice(KINDS)
        vis = rng.choice(("all_members", "levels", "staff_only"))
        status = rng.choice(("published", "connecting"))
        valid_until = rng.choice((
            datetime(2026, 12, 31, tzinfo=timezone.utc),
            datetime(2026, 11, 1, tzinfo=timezone.utc),
        ))
        item = make_item(
            session, org_ids, pub, kind=kind, title=f"random-item-{i}",
            status=status, visibility=vis,
            visible_levels=(("premium",) if vis == "levels" and rng.random() < 0.5 else ("standard", "premium")) if vis == "levels" else (),
            valid_until=valid_until,
            staff_note=(f"staff-note-secret-{i}" if vis == "staff_only" else None),
        )
        name = rng.choice(TAGS)
        if rng.random() < 0.7 and name not in created_tag_names:
            created_tag_names.add(name)
            tag_item(session, item, make_tag(session, org_ids, name))
        if vis == "staff_only":
            staff_only_ids.add(item.id)
    session.commit()
    return staff_only_ids


def test_200_random_queries_zero_staff_only(session, org_ids):
    rng = random.Random(SEED)
    staff_only_ids = _random_world(session, org_ids, rng)
    assert staff_only_ids, "fixture must contain staff_only rows so the test can fail"

    principals = [
        visitor_ctx(),
        make_member_ctx(org_ids, tier="standard"),
        make_member_ctx(org_ids, tier="premium"),
        make_member_ctx(org_ids, tier=None),
    ]

    occurrences = 0
    secret_notes = 0
    returned_ids = set()
    for _ in range(QUERY_COUNT):
        ctx = rng.choice(principals)
        filters = ItemFilters(
            kind=rng.choice(KINDS + (None,)),
            tag=rng.choice(TAGS + (None,)),
            industry=rng.choice(INDUSTRIES + (None,)),
        )
        page = PageRequest(page=rng.randint(1, 3), page_size=rng.choice((5, 10, 20)))
        result = list_visible_items(ctx, filters, page, session=session, now=T0)
        raw = json.dumps(result, ensure_ascii=False)
        occurrences += raw.count("staff_only")
        # staff_only rows carry unique secret staff notes: any leak of their
        # fields would surface these markers in the payload
        secret_notes += raw.count("staff-note-secret")
        returned_ids.update(uuid.UUID(row["id"]) for row in result["items"])

    assert occurrences == 0
    assert secret_notes == 0
    assert not (returned_ids & staff_only_ids)
