# SDNFlowGuard Operational Runbook

## Daily Verification
1. `.\scripts\manage.ps1 check` — confirm all 7 ports ONLINE and 5 HTTP 200 readiness checks.
2. `.\scripts\manage.ps1 status-topo` — confirm active switches, hosts, and directed links.
3. Inspect `GET /api/health` (`defense_mode`, `database_exists`) and `GET /api/detector-status` (`state`, `cycles`, `last_error`).

## Safe Deployment Modes
- **Default Safe Mode (`DRY_RUN`):** `docker compose up -d` (observations and audit active; zero ONOS mutations).
- **Controlled Lab Active Mode:** `docker compose -f docker-compose.yml -f docker-compose.lab.yml up -d` (explicitly enables `ACTIVE_ENFORCEMENT` for isolated Mininet lab testing).

## Recovery Procedures
- **ONOS 503 / Raft Bind Conflict after IP change:** Stop topology if needed, recreate `onos` (`docker compose up -d --no-deps --pull never --force-recreate onos`), restart Mininet topology (`manage.ps1 start-topo`).
- **SQLite Backup & Restore:** Use SQLite Online Backup API (`sqlite3.Connection.backup()`) — never copy live WAL files raw while writing.
- **Emergency Unblock:** Call `POST /api/defense/rollback` with `{"srcIp": "<ip>", "dry_run": false}` and authenticated `X-SDNFlow-API-Key`, then verify `GET /onos/v1/acl/rules`.
