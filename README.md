# resource-visibility-service

Visibility filtering & member-side query service for a business-membership
resource hall (ticket S3-MATCH-008 scope). Two service functions consumed by
the mini-program resource hall (pages & HTTP controllers live in S3-MINI):

- `list_visible_items(member_ctx, filters, page)` → `{"items": [...], "total": int, "page": int, "page_size": int}`
- `get_visible_item(member_ctx, id)` → whitelisted dict or `None`

All data is fictional; no client names; configuration is read from
environment variables only; no third-party SDK that sends data abroad.

## Visibility contract (enforced as SQL WHERE predicates — no in-memory re-filtering)

| rule | enforcement |
|---|---|
| "已认证会员" semantics | `MemberContext.authenticated=True` means the member passed certification (S2-IAM sets it from the member's certification state; `Member.is_certified` is the stored flag). Unauthenticated or uncertified callers get no rows. |
| only `published` or `connecting` and within validity window | `status IN ('published','connecting') AND valid_until > now` (strict `>`; expiring exactly at `now` = expired) |
| `all_members` → visible to authenticated members | OR-branch on the visibility predicate |
| `levels` → only when the member's current tier ∈ `visible_levels` | quote-anchored JSON-text match in SQL: `CAST(visible_levels AS VARCHAR) LIKE '%"tier"%'` (portable SQLite/PG; `"premium"` cannot match `"premium_plus"`) |
| `staff_only` → never returned | excluded by construction (fail-closed: any visibility outside {all_members, levels} is filtered out) |
| `visible_levels = []` behaves as `staff_only` | empty array never matches the LIKE (fail-closed) |
| unauthenticated visitor | empty list / `None` before any DB access |
| soft-deleted rows (`deleted_at` set) | excluded |
| org/site scoping | `org_id = ctx.org_id AND site_id = ctx.site_id` |

## Whitelist serializer

`resource_visibility.serializer.WHITELIST` is the single source of truth:

```
id, kind, title, description, tags, publisher_short_name,
publisher_industry, valid_until, published_at, can_connect
```

- every serialized payload contains exactly this key set (no more, no fewer);
- `tags` is a list of tag names (plain strings);
- `publisher_short_name` may be `None` when the publisher set no short name
  (`publisher_industry` is always present) — the key set stays identical;
- `can_connect` mirrors the publisher's `accepts_connection` toggle: `False`
  while the publisher paused incoming connections;
- forbidden fields (`contact_id`, `phone`, `email`, `wechat`, `staff_note`,
  `ai_extract`, `review_state`, `review_reason`) exist on the row model so the
  whitelist is the only path out; tests assert they can never appear in a
  payload.

## Integration point for S3-MINI

```python
from resource_visibility import MemberContext, ItemFilters, PageRequest
from resource_visibility import list_visible_items, get_visible_item

# S2-IAM builds the principal; inject your SQLAlchemy session:
page = list_visible_items(member_ctx, ItemFilters(kind="supply"),
                          PageRequest(page=1, page_size=20), session=session)
one = get_visible_item(member_ctx, item_id, session=session)
```

`member_ctx` comes from S2-IAM (identity/roles/data scope); `session` is the
caller's SQLAlchemy 2 `Session`. Without an injected session, a fallback
session is built from `DATABASE_URL` (environment only). An injectable `now`
keyword pins the clock (tests use it); production calls omit it.

Dependencies on other tickets are stubs/fixtures only (S2-CRM member object,
S2-IAM principal) — see `resource_visibility/contexts.py` and the `Member`
model; no network calls.

## Run & test

```
pip install -r requirements.txt            # + requirements-pg.txt for PostgreSQL
pytest -v                                   # default: file-based SQLite
DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/db pytest -v   # PostgreSQL 16
```

The schema is created strictly by the Alembic migration
(`alembic upgrade head`, executed automatically by the test fixtures —
never via `metadata.create_all`). `alembic upgrade head` works standalone
against `DATABASE_URL` for deployments.

### Verification record (real runs, original outputs)

Environment 1 — Windows 10 (build 19045), Python 3.13.14, SQLAlchemy 2.1.8,
Alembic 1.20.1, pytest 9.2.0, PostgreSQL 16.9 (`SELECT version()` →
`PostgreSQL 16.9, compiled by Visual C++ build 1943, 64-bit`),
`DATABASE_URL=postgresql+psycopg2://postgres@127.0.0.1:5433/visibility_test`:

```
$ pytest -v
tests\test_expiry_and_visitor.py .....                                   [ 16%]
tests\test_get_visible_item.py ...                                       [ 25%]
tests\test_random_queries.py .                                           [ 29%]
tests\test_sql_level_filtering.py ...                                    [ 38%]
tests\test_visibility_matrix.py .............                            [ 80%]
tests\test_whitelist_serializer.py ......                                [100%]

============================= 32 passed in 2.26s ==============================
```

Environment 2 — same machine, default SQLite backend:

```
$ pytest -v
tests\test_expiry_and_visitor.py .....                                   [ 16%]
tests\test_get_visible_item.py ...                                       [ 25%]
tests\test_random_queries.py .                                           [ 29%]
tests\test_sql_level_filtering.py ...                                    [ 38%]
tests\test_visibility_matrix.py .............                            [ 80%]
tests\test_whitelist_serializer.py ......                                [100%]

============================= 32 passed in 2.61s ==============================
```

CI runs the same suite on Python 3.11 (ubuntu-latest) twice: once on SQLite
and once against a real `postgres:16` service container (see
`.github/workflows/ci.yml`, jobs `test-sqlite` / `test-postgres16`).

### What each acceptance criterion maps to

1. **3 visibility scopes × 3 member tiers matrix** → `tests/test_visibility_matrix.py`
   (9 parametrized cells + fail-closed edges: empty `visible_levels`,
   tier-less member, draft status, wrong org).
2. **Response JSON key set identical to whitelist** → `tests/test_whitelist_serializer.py`
   (exact `set(keys) == WHITELIST` on list rows *and* single-item payloads;
   forbidden-field names asserted absent, incl. `phone`/`email`/`wechat`).
3. **200 seeded random queries, zero `staff_only` occurrences** →
   `tests/test_random_queries.py` (seed 1996, reproducible; fixture contains
   `staff_only` rows so the test can fail).
4. **Expired items & unauthenticated visitors return empty** →
   `tests/test_expiry_and_visitor.py` (strict `valid_until > now` boundary
   fixture at the exact timestamp; visitor list/get both empty).
5. **SQL-level filtering** → `tests/test_sql_level_filtering.py` (real cursor
   event capture: visibility/status/validity/org/site/soft-delete/filter
   predicates + `LIMIT/OFFSET` present in executed SQL; statement-count bound
   proves no N+1 on tags; `"premium"` vs `"premium_plus"` LIKE trap).

## Layout

```
resource_visibility/   models.py, contexts.py, serializer.py, service.py, config.py
alembic/               env.py + versions/0001_initial_schema.py (5 tables)
tests/                 conftest + 6 test modules (32 tests)
.github/workflows/     ci.yml (SQLite job + PostgreSQL 16 job)
```

## Notes

- The platform-wide conventions (UUID pk, org_id/site_id, created_at/
  created_by/updated_at/deleted_at soft delete, env-only config, no
  cross-border-data SDKs) are applied. Exemption: `item_tags` is a pure
  association table (composite pk of two FKs) and carries no convention
  columns. This ticket has no amount fields; pgvector/Redis are not required
  by this service's scope.
- Python 3.11+ / SQLAlchemy 2 / Alembic / PostgreSQL 16; SQLite is the
  zero-config dev/test backend.
