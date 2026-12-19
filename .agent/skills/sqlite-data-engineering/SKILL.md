---
name: sqlite-data-engineering
description: >-
  Architect unified SQLite schemas, versioned migrations, WAL concurrency, upserts, retention, and tombstones. Use when editing `database.py`, `sqlite_repository.py`, or DB queries.
---

# Skill: sqlite-data-engineering

## Objective
Architect unified SQLite schemas, versioned migrations, WAL concurrency, upserts, retention, and tombstones.

## Activation Trigger
Use when editing `database.py`, `sqlite_repository.py`, or DB queries.

## Procedure
1. Enable `WAL`, `busy_timeout`, `synchronous=NORMAL`, `foreign_keys=ON`.
2. Run versioned idempotent migrations preserving all legacy rows.
3. Use transactional upsert + reconciliation (`first_seen_utc`, `last_seen_utc`, `REMOVED`).
4. Record `flow_tombstones` on explicit history deletion.

## Guardrails
Never execute `DELETE FROM flows` on snapshot sync or delete audit logs.

## Workspace Tools & Targets
- backend/app/database.py, backend/sdnflowguard/infrastructure/persistence/sqlite_repository.py

## Official References
- SQLite Official Documentation (WAL, UPSERT, Online Backup API)

## Acceptance Criteria
- `PRAGMA integrity_check` ok; migration preserves 100% legacy rows; zero lock errors.
