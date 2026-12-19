# Changelog

All notable changes to **SDNFlowGuard** are documented in this file.

## [v1.0.0] — 2026-12-19 (Final Portfolio Release Hardening & E2E Smoke Suite)

### Added & Fixed (P0–P6 Final Engineering Pass)
- **Backup & Audit:** Created Git tag `backup/pre-final`; completed 5-angle engineering audits (`docs/audit/P1A..P1E`) applying all 20 workspace skills; documented preserved backend dual-layer boundaries in `docs/architecture/CURRENT_ARCHITECTURE.md`.
- **Playwright Offline E2E Smoke Suite (`frontend/e2e/`, `frontend/playwright.config.js`):** Added `@playwright/test` strictly as a `devDependency` (zero runtime dependency changes), `npm run e2e` script, and CI step in `.github/workflows/sdn_flowguard_ci.yml`. Covers all 7 core routes + `/traffic` alias, `DRY_RUN` + `Safety Gate` visibility (0 live enforcement calls), VI/EN language switch, Light/Dark theme switch, and zero console/network errors across desktop (`1280×800`) and mobile (`390×844`) viewports using `page.route` API mocks.
- **Root-Cause Fixes:** Upgraded `frontend/src/index.js` from deprecated React 17 `ReactDOM.render` to React 18 `createRoot`; ignored expected cleanup `AbortError`/`ERR_CANCELED` in `frontend/src/components/SecurityAlertsTable.js`; fixed `README.md` logo width (`190`) passing `verify_readme_screenshots.py` + `test_readme_integrity.py`; aligned CI unittest discovery with `-t backend`.
- **Repository Hygiene & Documentation Sync:** Archived duplicate runbooks (`DEMO_RUNBOOK.md`, `RUNBOOK_AND_DEMO_GUIDE.md`) and superseded audits (`ENGINEERING_AUDIT.md`, `FINAL_V21_ENGINEERING_AUDIT.md`) to `docs/archive/` via `git mv` with `Superseded by` notices; synced `.env.example` with all 16 active `SDNFLOW_*` runtime vars; hardened `.gitignore` (`build`, `dist`, `*.log`, `*.db*`, `playwright-report`, `test-results`); synced `README.md` sections 10–12 honestly noting Portfolio-ready limits, Production `NOT READY` (`AC-13 BLOCKED`), and offline Docker/ONOS `BLOCKED/NOT RUN` status.

### Previous v1.0.0 Freeze Highlights (2026-12-14)

### Security & Fail-Closed Enforcement
- Enforced fail-closed operator authentication (`require_operator_auth()` in `backend/sdnflowguard/interfaces/http/security.py`) across all state-changing endpoints (`/api/block`, `/api/unblock`, `/api/rate-limit`, `/api/redirect`, `/api/defense/rollback`, `/api/save-settings`, `/api/ignore`, `/api/save-flows`, `/api/flows/delete`, `DELETE /api/flows`, `/webhook`): returns HTTP `403` when `SDNFLOW_API_KEY` is unconfigured and HTTP `401` on missing/invalid `X-SDNFlow-API-Key`.
- Replaced client-supplied identity/role headers (`adminOrAutomated`, `operator`) with server-derived identities (`"Admin"`, `"AuthenticatedOperator"`) and marked `/api/defense/safety-check` as `simulation_only: true`.
- Enforced Safety Gate blast-radius limits (`IPv4 >= /24`, `IPv6 >= /64`), protected infrastructure CIDRs (`10.0.0.254`, `8.8.8.8`, `1.1.1.1`, loopback, multicast, unspecified, default route), strict `TEST`/`LIVE` separation (`test_only=True` rejected with `403`), and port-counter anti-auto-block (`OBSERVE` / `SUSPECTED_PORT_ANOMALY` retained without independent packet/UTC corroboration).
- Separated fail-safe base runtime (`docker-compose.yml`, `SDNFLOW_DEFENSE_MODE=DRY_RUN`) from explicit isolated lab enforcement (`docker-compose.lab.yml`, `SDNFLOW_LAB_DEFENSE_MODE` / `SDNFLOW_LAB_API_KEY`).
- Added browser **Operator Session Authentication (`X-SDNFlow-API-Key`)** panel in `SystemSettings.js` backed strictly by `sessionStorage` (`type="password"`, zero secrets in frontend source/bundle/`localStorage`).

### SDN / OpenFlow 1.3 Dataplane & Telemetry
- Fixed ONOS `PointToPointIntent` traffic redirection (`backend/app/generator.py`) to match `IPV4_SRC` with `L3MODIFICATION (IPV4_DST)` and `L2MODIFICATION (ETH_DST)` at `priority=40000`, verified live on OVS (`15/15` probes diverted to Honeypot `h6`, `0/15` to `h1`).
- Verified OpenFlow 1.3 `OFPMF_KBPS` `500 kbps` meter steady-state accuracy (`2.5s` warm-up + `8.0s` steady window): **`501.06 kbps` L2 wire (`+0.21%` error)** within `±10%` acceptance tolerance, with exact OVS `meter-stats` drop accounting (`3,276/4,025` packets dropped, `749` forwarded) and full post-cleanup recovery.
- Added explicit collector overflow observability in `backend/collectors/onos_port_elk_collector.py` and `GET /api/collector-status` (`dropped_events_total`, `buffered_events`, `buffer_capacity`, `buffer_utilization_pct`, `state: HEALTHY|BACKPRESSURE|DEGRADED`, structured `[OVERFLOW_DROP]` warnings).

### Storage, Reporting & UI Polish
- Fixed SQLite flow history deletion (`backend/app/database.py` `delete_flow_history()`) to delete by non-null SQLite `rowid` and verify `cur.rowcount > 0`, closing a bug where legacy rows with `id IS NULL` survived deletion despite tombstone creation.
- Made `backend/app/report.py` report live runtime `defense_mode` instead of hardcoding `DRY_RUN`, and verified JSON/PDF parity (`application/pdf`, pagination, filters, `Asia/Ho_Chi_Minh UTC+07:00`, severity, provenance, enforcement status).
- Added React route aliases (`/traffic` -> `/traffic-overview`, `/anomalies` -> `/anomaly-detection`, `/manual-control` -> `/manual-traffic-control`), localized English `"e.g., ..."` placeholders (zero `"vd:"` in EN mode), removed duplicate record count text on `/reports`, and fixed `ManualTrafficControl` Rate Limit Policy Preview target subject.

### Verification Baseline (v1.0.0)
- **Backend:** `92/92` Python syntax PASS, `125/125` automated tests PASS, `pip check` clean, `0` `.pyc` outside `venv`.
- **Frontend:** ESLint `--max-warnings=0` PASS, `10/10` Jest suites (`56/56` tests) PASS, `CI=true npm run build` PASS, `0` secret hits in `frontend/src/` and `frontend/build/`.
- **Runtime:** `6/6` Docker containers UP, base stack restored to fail-safe `DRY_RUN`, ONOS clean (`6` switches, `9` hosts, `10` links, `24` flows, `0` ACLs, `0` intents, `0` meters), SQLite WAL `integrity=ok`.
- **Base Git Revision:** `45576c7` on branch `main` (uncommitted v1.0.0 release candidate working tree; ready for user review/commit/tag).
