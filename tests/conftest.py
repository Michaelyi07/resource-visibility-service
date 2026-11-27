"""Shared fixtures.

Schema is created by running the Alembic migration (alembic upgrade head)
against the test database — never via metadata.create_all — so the migration
itself is exercised by every test run. DATABASE_URL env var switches the
backend (PostgreSQL 16 CI job); default is a file-based SQLite DB.

All fixture data is fictional.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete
from sqlalchemy.orm import Session

from resource_visibility.contexts import MemberContext
from resource_visibility.models import (
    Base,
    ItemTag,
    Member,
    Publisher,
    ResourceItem,
    Tag,
)



ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Fixed reference clock: "now" for all service calls in tests.
T0 = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)

TIERS = ("standard", "premium")


@pytest.fixture(scope="session")
def database_url(tmp_path_factory):
    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    db_path = tmp_path_factory.mktemp("db") / "visibility_test.sqlite3"
    return f"sqlite:///{db_path}"


@pytest.fixture(scope="session")
def engine(database_url):
    """Engine bound to a schema created strictly via alembic upgrade head."""
    import sqlalchemy as sa

    eng = sa.create_engine(database_url, future=True)

    if eng.dialect.name == "sqlite":
        # Test-only speed knobs: skip fsync per commit (file-based DB is
        # disposable; the PostgreSQL CI job runs without these).
        from sqlalchemy import event

        @event.listens_for(eng, "connect")
        def _sqlite_speed(dbapi_conn, _record):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA synchronous=OFF")
            cur.execute("PRAGMA journal_mode=MEMORY")
            cur.close()

    cfg = Config(os.path.join(ROOT, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(ROOT, "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(cfg, "head")
    yield eng
    eng.dispose()


@pytest.fixture(autouse=True)
def clean_tables(engine):
    """Wipe all rows before each test (schema from the migration persists)."""
    with engine.begin() as conn:
        for table in (ItemTag.__table__, Tag.__table__, ResourceItem.__table__,
                      Publisher.__table__, Member.__table__):
            conn.execute(delete(table))
    yield


@pytest.fixture
def session(engine):
    sess = Session(engine, expire_on_commit=False)
    try:
        yield sess
    finally:
        sess.rollback()
        sess.close()


@pytest.fixture
def org_ids():
    return uuid.uuid4(), uuid.uuid4()


def make_publisher(session, org_ids, *, name="Acle Ltd", short_name="Acle",
                   industry="advanced materials", accepts_connection=True):
    pub = Publisher(
        name=name, short_name=short_name, industry=industry,
        accepts_connection=accepts_connection,
        org_id=org_ids[0], site_id=org_ids[1], created_by=None,
    )
    session.add(pub)
    session.flush()  # generate id before items reference it
    return pub


def make_item(session, org_ids, publisher, *, kind="supply", title="item",
              description="fictional description", status="published",
              visibility="all_members", visible_levels=(),
              valid_until=datetime(2026, 12, 31, tzinfo=timezone.utc),
              published_at=datetime(2026, 11, 20, tzinfo=timezone.utc),
              contact_id=None, staff_note=None, ai_extract=None,
              review_state=None, review_reason=None, deleted_at=None):
    item = ResourceItem(
        kind=kind, title=title, description=description, status=status,
        visibility=visibility, visible_levels=list(visible_levels),
        valid_until=valid_until, published_at=published_at,
        publisher_id=publisher.id, contact_id=contact_id,
        staff_note=staff_note, ai_extract=ai_extract,
        review_state=review_state, review_reason=review_reason,
        deleted_at=deleted_at, org_id=org_ids[0], site_id=org_ids[1],
    )
    session.add(item)
    session.flush()
    return item


def make_tag(session, org_ids, name):
    tag = Tag(name=name, org_id=org_ids[0], site_id=org_ids[1])
    session.add(tag)
    session.flush()
    return tag


def tag_item(session, item, tag):
    session.add(ItemTag(item_id=item.id, tag_id=tag.id))
    return item


def make_member_ctx(org_ids, *, tier="standard", authenticated=True):
    return MemberContext(
        authenticated=authenticated, member_id=uuid.uuid4(), tier=tier,
        org_id=org_ids[0], site_id=org_ids[1],
    )


def visitor_ctx():
    return MemberContext()  # unauthenticated visitor


def wrong_org_ctx(tier="standard"):
    return MemberContext(
        authenticated=True, member_id=uuid.uuid4(), tier=tier,
        org_id=uuid.uuid4(), site_id=uuid.uuid4(),
    )
