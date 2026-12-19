# SDNFlowGuard — Final Release Freeze v1.0.0 Engineering Report

**Release:** `v1.0.0` (Portfolio Release Freeze)  
**Date:** 2026-12-14 (UTC+7)  
**Workspace:** `D:\Project\Nhom02_SDNFlowGuard`  
**Base Git Revision:** `45576c7` (`main`, uncommitted working tree verified clean via `git diff --check`)  
**Verdict:** **PORTFOLIO-READY — READY FOR v1.0.0 FREEZE (14/14 engineering & isolated-lab acceptance criteria PASS; enterprise production prerequisite `AC-13` truthfully documented as `BLOCKED` outside local lab scope).**

---

## 1. Defects Fixed (Audit + Release Freeze v1.0.0)
1. **Fail-Open Mutating Admin Endpoints (`security.py`, `run.py`, `reception.py`):** Added fail-closed `require_operator_auth()` returning `403` when `SDNFLOW_API_KEY` is unconfigured and `401` on missing/invalid keys across all mutating endpoints (`/api/save-settings`, `/api/flows/delete`, `DELETE /api/flows`, `/api/ignore`, `/api/save-flows`, `/api/block`, `/api/unblock`, `/api/rate-limit`, `/api/redirect`, `/api/defense/rollback`, `/webhook`).
2. **Client-Controlled Identity & Evidence Trust (`run.py`, `routes.py`):** Enforced server-derived identities (`"Admin"`, `"AuthenticatedOperator"`) and marked `/api/defense/safety-check` as `simulation_only: true`.
3. **Blast-Radius CIDR Protection (`safety_gate.py`):** Enforced maximum allowed prefix scope (`IPv4 >= /24`, `IPv6 >= /64`) rejecting broader subnets (`/16`, `/8`) with `403 REJECTED_BY_SAFETY_GATE`.
4. **ONOS Traffic Redirection Selector/Treatment Bug (`generator.py`, `controller_actions.py`):** Reengineered `point_to_point_intent()` to match `IPV4_SRC` with `L3MODIFICATION (IPV4_DST)` + `L2MODIFICATION (ETH_DST)` at `priority=40000` (verified `15/15` packets diverted to Honeypot `h6`, `0/15` to `h1`).
5. **ELK Collector Silent Buffer Drops (`onos_port_elk_collector.py`, `run.py`):** Added `enqueue_buffered_event()`, `COLLECTOR_STATUS` (`dropped_events_total`, `buffered_events`, `buffer_capacity`, `buffer_utilization_pct`, `state: HEALTHY|BACKPRESSURE|DEGRADED`), structured `[OVERFLOW_DROP]` warnings, and `GET /api/collector-status` (also embedded under `GET /api/detector-status`).
6. **SQLite Legacy Row Deletion Bug (`database.py`):** Live Chrome testing caught that `delete_flow_history()` executed `DELETE FROM flows WHERE id = ?`, which failed to delete rows with nullable `id IS NULL` while still reporting `deleted_count: 1`. Fixed to delete by non-null `rowid` and count only `cur.rowcount > 0`; verified via regression test and Chrome re-test (`0` matching rows post-sync).
7. **Report Runtime Defense Mode (`report.py`):** Replaced hardcoded `"defense_mode": "DRY_RUN"` with dynamic `SDNFLOW_DEFENSE_MODE` lookup (defaulting safely to `DRY_RUN`).
8. **Frontend Auth UX & Polish (`SystemSettings.js`, `App.js`, `Reports.js`, `AnomalyDetection.js`, `ManualTrafficControl.js`, `Dashboard.js`, `i18n/*`):** Added password-masked `sessionStorage`-only Operator Session Auth panel, `/traffic`/`/anomalies`/`/manual-control` route aliases, localized EN `"e.g., ..."` placeholders (`0` `"vd:"` in EN), removed duplicate Reports count text, fixed Rate Limit Policy Preview `Target Subject`, registered Chart.js `Filler`, and fixed `Duration (s)` header.

## 2. Verified Live Dataplane & E2E Capabilities (Isolated Mininet/OVS/ONOS Lab)
- **OpenFlow 1.3 Meter Steady-State Accuracy (`500 kbps` target, `±10%` tolerance):**
  - Root cause of earlier `672.5 kbps` (+34.5%): prior `2.5s` un-warmed window captured OVS's default 1-second initial token bucket (`500 kbit`, `burst=False`), confirmed live (`0–2.5s` warm-up measured `696.89 kbps` L2 wire).
  - Steady-state re-test (`2.5s` warm-up + `8.0s` steady window, `h3 -> h1`, `1000 B` UDP / `1042 B` L2 wire): Baseline **`2919.12 kbps`** L2 wire → Metered steady-state **`501.06 kbps` L2 wire (`+0.21%` error)** / `480.86 kbps` UDP payload → Post-cleanup **`2919.73 kbps`**. Independent OVS `meter-stats s1`: `packet_in_count=4025`, `byte_in_count=4,194,050`, `band 0` dropped `3,276` packets (`3,413,592 B`), forwarded exact `749` packets.
- **Automatic Defense Pipeline & Guardrails:**
  - Controlled benign burst (`h2 -> h1`, ~180 pps, 16s) → ONOS counters → Collector (`HEALTHY`, `dropped_events_total=0`) → Logstash → Elasticsearch (`105,918` docs) → SQLite `SUSPECTED_PORT_ANOMALY` (`LIVE`) recorded for `10.0.0.2`/`10.0.0.1` with **zero auto-blocks** (`ONOS /acl/rules == []`), proving port-only anomalies remain `OBSERVE`.
  - Fail-closed guardrails verified live: unauthenticated `POST /api/block` → `401`, `test_only=True` → `403`, gateway `10.0.0.254` → `403`, blast-radius `10.0.0.0/16` → `403`.
  - Corroborated authorized Block (`10.0.0.2`) → ONOS ACL `0x9` → Mininet `h2 -> h1` ping **`100%` loss (`0/4`)** → SQLite audit `Block [RULE_INSTALLED]` → Rollback → ONOS ACL `[]` → ping **`0%` loss (`4/4`)**.
- **Authorized Honeypot Redirection:** `POST /api/redirect` (`10.0.0.3 -> 10.0.0.6`) delivered `15/15` probes to `h6` and `0/15` to `h1`; full cleanup verified.
- **Authenticated Chrome Browser Mutations:** Verified unauthenticated `401` on `/system-settings`; activated `sessionStorage`-only key (absent from `localStorage`) and verified HTTP `200` settings save, disposable flow history deletion (`0` rows post-sync, 24 live ONOS rules untouched), disposable TEST alert ignore (`10.0.0.99`), live Block/Unblock/Rate-Limit/Redirect, Safety Gate `403` on `10.0.0.254`, `/traffic` redirect, EN placeholders, non-duplicated Reports count, and PDF download (`application/pdf`, HTTP `200`).

## 3. Final Verification Summary
- **Backend:** `92/92` Python syntax PASS, **`125/125` unittest PASS** (`2.086s`), `pip check` clean, `0` `.pyc` outside `venv`.
- **Frontend:** ESLint `--max-warnings=0` PASS, **10/10 Jest suites (`56/56` tests) PASS**, `CI=true npm run build` PASS, `0` secret hits across `frontend/src/` and `frontend/build/`.
- **Runtime:** Restored to fail-safe `DRY_RUN`, `6/6` Docker containers UP, ONOS clean (`6` switches, `9` hosts, `10` links, `24` flows, `0` ACLs, `0` intents, `0` meters), Mininet `h2 -> h1` `0%` loss, SQLite WAL `integrity=ok` (`schema_version=2`, SHA-256 `4c99063fe8706193e742c9113feb90e231cd98c8c84d1ccc98d3956dec7515ad`).
- See `.agent/evals/ACCEPTANCE_MATRIX.md`, `.agent/evals/BENCHMARK_BASELINE.md`, and `CHANGELOG.md` for full evidence tables.
