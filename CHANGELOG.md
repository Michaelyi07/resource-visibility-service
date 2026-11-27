# Changelog

## 0.1.0 - 2026-11-28
- Initial deliverable (S3-MATCH-008 scope): `list_visible_items(member_ctx, filters, page)` and `get_visible_item(member_ctx, id)` service functions with SQL-level visibility filtering; whitelist serializer (key set constant `WHITELIST`); Alembic initial migration (publishers, resource_items, tags, item_tags, members); acceptance test suite (visibility matrix, whitelist key-set equality, 200 seeded random queries with zero staff_only occurrences, expiry/visitor boundary); README with integration notes; CI (SQLite job + PostgreSQL 16 job).
- Fictional data only; no client names; configuration read from environment variables only.
