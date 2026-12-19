---
trigger: model_decision
description: SQLite unified schema, migrations, WAL concurrency, and audit preservation
---

# Database Consistency Rules
- `backend/app/database.py` and `backend/sdnflowguard/infrastructure/persistence/sqlite_repository.py` must target the same canonical SQLite schema (`SDNFLOW_DB_PATH`).
- Never use `DELETE FROM flows` to replace snapshots; use transactional `UPSERT` with `first_seen_utc`, `last_seen_utc`, `lifecycle_state` (`ACTIVE`/`REMOVED`), and `deleted_at_utc` tombstones.
- Apply idempotent, versioned migrations (`schema_migrations`) without losing existing rows; enable `PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=15000`, `PRAGMA foreign_keys=ON`.
- Deleting flow history records must require authorization, create an audit record in `actions`, set tombstones/watermarks to prevent replay, and never alter live ONOS flow rules or audit logs.
