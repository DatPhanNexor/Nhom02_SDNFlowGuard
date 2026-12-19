---
description: Safely backup, migrate, and verify SQLite schema upgrades
---

# Workflow: Database Migration
1. Create timestamped SQLite online backup (`.backup`) outside Git-tracked source tree before migration.
2. Record pre-migration row counts (`flows`, `events`, `actions`, `settings`) and SHA-256.
3. Run idempotent `init_db()` versioned migrations (`schema_migrations`, WAL mode, indexes, `flow_tombstones`).
4. Verify `PRAGMA integrity_check` == `ok`, post-migration row counts >= pre-migration counts, and backup restore test passes.
