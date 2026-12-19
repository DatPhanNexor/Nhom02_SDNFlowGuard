# Architecture Decision Records (ADR)

## ADR-001: Unified SQLite Schema & Non-Destructive Flow Snapshot Reconciliation
- **Context:** `backend/app/database.py` used `DELETE FROM flows` and had a schema incompatible with `SQLiteRepository`.
- **Decision:** Consolidate both modules onto a single versioned SQLite schema (`schema_migrations`, WAL mode, `busy_timeout=15000`), using canonical `flow_parser.parse_onos_flow()`, composite flow identity `(device_id, table_id, id)`, transactional upsert (`first_seen_utc`, `last_seen_utc`, `lifecycle_state`), and `flow_tombstones` for explicit user history deletion.
- **Consequences:** Historical snapshots survive syncs; deleted history records cannot be resurrected by stale replays; live ONOS rules remain untouched by SQLite deletions.

## ADR-002: Fail-Closed Safety Gate & Environment Profile Separation
- **Context:** Prior lab changes relaxed manual override auth in `ACTIVE_ENFORCEMENT` and set `ACTIVE_ENFORCEMENT` in base `docker-compose.yml`.
- **Decision:** Base `docker-compose.yml` defaults to `DRY_RUN`; `docker-compose.lab.yml` provides the opt-in isolated lab profile. `SafetyGate` requires verified `is_operator_authenticated` for live manual mutations unless explicit isolated lab override (`SDNFLOW_ALLOW_LAB_UNAUTHENTICATED_ENFORCEMENT=true`) is configured. Automated enforcement requires corroborated host/packet attribution and never fires on port-counter-only anomalies.
- **Consequences:** Enterprise deployment fails closed by default; lab demos remain reproducible with explicit opt-in.

## ADR-003: Honest Telemetry Attribution & Idempotent ELK Delivery
- **Context:** `query_elastic.py` fell back `source.ip` to `queried_ip`, and Logstash lacked deterministic `document_id`.
- **Decision:** Keep explicit IP attribution separate from query-time topology correlation (`attribution_status`), and set `document_id => "%{event_id}"` in Logstash with bounded retry buffer in the collector.
- **Consequences:** Eliminates false attribution and retry duplicates.

## ADR-004: Native Antigravity Workspace Customization Integration
- **Context:** Antigravity natively discovers `.agent/rules/*.md`, `.agent/skills/*/SKILL.md`, and root `AGENTS.md`.
- **Decision:** Store canonical rules, skills, workflows, subagents, evals, and docs under `.agent/` with a thin `AGENTS.md` root adapter referencing `.agent/rules/` (no duplicated rule prose).
