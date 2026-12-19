# P1a — Architecture & Data-Flow Audit

**Skills applied:** `architecture-code-review`, `python-flask-backend`, `react-frontend`, `sdn-network-engineering`  
**Scope:** End-to-end flow (`collector -> defense -> SQLite -> API -> React`), module boundaries, duplication/coupling, and alignment against `.agent/docs/ARCHITECTURE.md` & `DATA_CONTRACTS.md`.

## 1. End-to-End Data Flow Verification
- **Telemetry Ingestion:** `backend/collectors/onos_port_elk_collector.py` polls ONOS `/statistics/ports` + `/hosts` (single-instance lock, counter-reset safe, bounded 200-event retry buffer with `dropped_events_total` + `GET /api/collector-status`) -> Logstash `01-sdnflowguard.conf` (deterministic SHA-256 `document_id`) -> Elasticsearch `sdnflowguard-events-*`.
- **Detection & Defense:** `backend/collectors/sdn_reliable_alert_monitor.py` & `backend/run.py` (`_store_detector_alert`) classify port-only anomalies as `SUSPECTED_PORT_ANOMALY` (`OBSERVE`) — never auto-blocking without corroborated packet/host + UTC evidence (`backend/defense/onos_host_evidence_correlator.py`). All enforcement flows through `backend/sdnflowguard/domain/policies/safety_gate.py`.
- **Persistence & API:** `backend/app/database.py` (WAL, `schema_migrations` v2, 8 tables, rowid-safe `delete_flow_history` + `flow_tombstones`) serves `41` Flask routes across `backend/run.py` and `backend/sdnflowguard/interfaces/http/routes.py`.
- **Presentation:** React 18 SPA (`frontend/src/pages/*`, `frontend/src/services/api.js`) renders UTC API payloads as `Asia/Ho_Chi_Minh (UTC+7)` (`dd/MM/yyyy HH:mm:ss UTC+7`) with bilingual `en`/`vi` i18n.

## 2. Duplication, Coupling & Layout Overlap (Preserved by Policy)
- **Backend Dual-Layer Overlap (Medium — Documented, Layout Preserved):** Legacy Flask modules under `backend/app/` (`database.py`, `controller_actions.py`, `report.py`, `topology.py`, `flow_parser.py`, `query_elastic.py`) coexist with Clean Architecture layers in `backend/sdnflowguard/` (`domain/`, `application/`, `infrastructure/`, `interfaces/`), while `backend/collectors/` and `backend/defense/` hold worker/forensic code. Both layers converge on the unified SQLite schema (`SDNFLOW_DB_PATH`). Layout is intentionally preserved per Rule 5; boundary notes added to `docs/architecture/CURRENT_ARCHITECTURE.md`.
- **Polling Wrapper Duplication (Low):** `Dashboard`, `DecisionLogs`, `Reports`, `AnomalyDetection`, `OnosLiveFlows`, and `TrafficOverview` (stored flows) use `startPolling()` from `src/services/api.js`, while `LiveSdnSummary`, `SdnPortRates`, and `TrafficOverview` (topology) use manual `setInterval` with `document.visibilityState === 'visible'` guards and `clearInterval` cleanup. Safe, zero leaks, minor stylistic duplication.

## 3. Contract & Docs Alignment vs Code
- **SQLite Schema vs `DATA_CONTRACTS.md`:** **MATCH** — all 8 tables (`settings`, `alerts`, `flows`, `events`, `actions`, `schema_migrations`, `flow_tombstones`, `sync_metadata`) and `GET /api/get-flows` pagination/counts/lifecycle fields match implementation.
- **Endpoints & Cache:** All 41 routes match documented contracts; no hidden stale server-side response cache exists (ONOS/ELK/SQLite queried directly with bounded timeouts).
- **Finding (High — Red Gate in P0):** `README.md` logo `width="260"` violates `scripts/verify_readme_screenshots.py` (`180–200`), causing `test_readme_integrity.py` (`131/132`) and CI step `Verify README Evidence Links` to fail. Scheduled for P2/P5 fix.
