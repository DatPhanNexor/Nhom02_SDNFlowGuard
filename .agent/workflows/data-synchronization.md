---
description: Verify ONOS -> SQLite flow history sync and ONOS -> ELK telemetry sync
---

# Workflow: Data Synchronization
1. Check background flow sync status via `GET /api/get-flows` metadata (`sync_status`, `last_synced_utc`, `stale`).
2. Verify `flows` upsert preserves `first_seen_utc`, updates `last_seen_utc`, marks absent flows `REMOVED`, and respects `flow_tombstones`.
3. Check `onos_port_elk_collector.py` single-instance lock, interval, retry/backoff, and `event_id` idempotency in Logstash.
4. Confirm Dashboard, Traffic Overview, Anomaly Detection, Decision Logs, and Reports reflect consistent UTC->UTC+7 timestamps.
