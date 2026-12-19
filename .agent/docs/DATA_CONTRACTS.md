# SDNFlowGuard Data & API Contracts

## Timestamp & Provenance Standard
- **Storage & JSON API:** UTC ISO-8601 ending in `Z` (e.g., `2026-12-14T09:13:40.038500Z`).
- **UI & PDF Display:** `Asia/Ho_Chi_Minh (UTC+7)` formatted as `dd/MM/yyyy HH:mm:ss UTC+7`.
- **Provenance Values:** `LIVE`, `HISTORICAL`, `TEST`, `SAMPLE`.
- **Service Health States:** `HEALTHY`, `NO_DATA`, `STALE`, `PARTIAL`, `OFFLINE`, `QUERY_ERROR`.

## Stored Flow Snapshot Contract (`GET /api/get-flows`)
- Query params: `page` (default `1`), `page_size` (default `50`, max `500`), `device_id`, `state`, `lifecycle_state` (`ACTIVE`/`REMOVED`/`ALL`), `app_id`, `search`, `sort_by`, `sort_dir`, `include_deleted` (`false`).
- Response preserves `data: [...]` for backward compatibility and adds `pagination`, `sync_status`, `last_synced_utc`, `stale`, `counts`.
- Row fields: `flow_key`, `id`, `device_id`, `table_id`, `priority`, `app_id`, `source_ip`, `destination_ip`, `source_mac`, `destination_mac`, `protocol`, `eth_type`, `ip_proto`, `in_port`, `output_ports`, `output_port`, `bytes`, `packets`, `duration_seconds`, `state`, `lifecycle_state`, `match_criteria`, `selector_json`, `treatment_json`, `first_seen_utc`, `last_seen_utc`, `removed_at_utc`, `observation_count`, `provenance` (plus legacy aliases `bandwidth`=`bytes` for backward compatibility, documented as byte counter — NOT instantaneous bandwidth).

## Flow History Deletion & Retention Endpoints
- `POST /api/flows/retention-preview`: returns matching count and sample IDs for `older_than_days` or `start_utc`/`end_utc` without deleting.
- `DELETE /api/flows` (or `POST /api/flows/delete`): requires operator authorization + `confirm: true`; supports `flow_keys` (single/multi) or time range (`start_utc`/`end_utc`/`older_than_days`); records audit entry in `actions`, inserts `flow_tombstones`, and never modifies ONOS live flows or `actions`.

## Enforcement Status Contract
- Distinct states: `REQUESTED`, `DRY_RUN_SIMULATED`, `APPROVAL_REQUIRED`, `REJECTED_BY_SAFETY_GATE`, `RULE_INSTALLED`, `DATAPLANE_VERIFIED`, `FAILED`, `ROLLBACK_VERIFIED`, `ROLLBACK_SKIPPED_NO_RULE`.
