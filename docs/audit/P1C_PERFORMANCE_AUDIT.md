# P1c — Performance & Resource Hygiene Audit

**Skills applied:** `performance-profiling`, `sqlite-data-engineering`, `observability-sre`  
**Method:** Read-only SQLite `EXPLAIN QUERY PLAN` (`mode=ro&immutable=1`) + in-process Flask `test_client` benchmark against a temporary DB copy (preserving `database/*.db` SHA-256 unchanged), plus static timer/listener audit across `frontend/src/`. Live Docker/ONOS benchmark remains `BLOCKED` in this offline pass (prior live 225-request baseline preserved in `.agent/evals/BENCHMARK_BASELINE.md`).

## 1. SQLite Index & Query Plan Measurements
| Table | Rows | Existing Indexes | Hot Query Plan | Measured p95 (30 runs) |
|---|---:|---|---|---:|
| `flows` | 36 | `idx_flows_app_id`, `idx_flows_device_lifecycle`, `idx_flows_last_seen`, `idx_flows_flow_key` | `SCAN flows USING INDEX idx_flows_last_seen` | `0.181 ms` |
| `flows` (by device) | 36 | `idx_flows_device_lifecycle` | `SEARCH flows USING INDEX idx_flows_device_lifecycle (device_id=?)` | `0.093 ms` |
| `events` | 29 | `idx_events_timestamp`, `idx_events_alert_key` | `SCAN events USING INDEX idx_events_timestamp` | `0.081 ms` |
| `actions` | 147 | `idx_actions_timestamp` | `SCAN actions USING INDEX idx_actions_timestamp` | `0.060 ms` |
| `events` / `actions` by `source_ip` | 29 / 147 | None (`SCAN`) | Full table scan (sub-millisecond at <200 rows) | `0.022 / 0.044 ms` |

- **Verdict:** No measured SQLite bottleneck (`<0.2 ms` p95). Per Rule 1 (no SQLite schema edits) and P1c (optimize only on measured bottleneck), no schema migration or extra index is added now; add `idx_events_source_ip` / `idx_actions_source_ip` only if table size exceeds ~10,000 rows.

## 2. In-Process Flask API Latency (Temp DB Copy, 3 Warmup + 25 Samples/Endpoint)
| Endpoint | Success | p50 (ms) | p95 (ms) | Max (ms) |
|---|---:|---:|---:|---:|
| `GET /api/collector-status` | 25/25 | 0.17 | 0.18 | 0.18 |
| `GET /api/health` | 25/25 | 0.47 | 0.69 | 1.10 |
| `GET /api/get-anomalies` | 25/25 | 1.95 | 2.15 | 2.64 |
| `GET /api/get-actions` | 25/25 | 2.36 | 2.69 | 2.81 |
| `GET /api/get-flows?page=1&page_size=25` | 25/25 | 2.50 | 3.26 | 3.63 |
| `GET /api/get-report?report_type=actions&time_range=last_30d` | 25/25 | 7.12 | 7.84 | 7.94 |

- **Verdict:** Every SQLite-backed endpoint completes in `<8 ms` p95 with `0%` errors. Adding in-memory caching is unnecessary and would introduce cache-invalidation risk.

## 3. Frontend Polling, Listeners & Connection Hygiene
- Static audit across `frontend/src/` confirmed **100% matched teardown**: `setInterval/clearInterval` (`1/1` in `LiveSdnSummary`, `SdnPortRates`, `TrafficOverview`), `addEventListener/removeEventListener` (`1/1` in `SecurityAlertsTable`, `ThemeContext`; `2/2` in `api.js`), and `startPolling` (abort + hidden-tab pause) on all other pages.
- All `setInterval` blocks guard with `document.visibilityState === 'visible'`. SQLite connections use context-managed `get_connection()` with `WAL` + `busy_timeout`. No timer, event-listener, or connection leaks identified.
