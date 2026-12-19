# P1e — Operations, DevSecOps, ELK & SDN Lab Audit

**Skills applied:** `docker-devsecops`, `elasticsearch-logstash-kibana`, `openflow-onos-engineering`, `mininet-openvswitch`, `network-telemetry`  
**Note:** Live Docker/Compose daemon, ONOS controller, and WSL2/Mininet lab verification are explicitly `BLOCKED` in this offline pass; audit is based on static configuration, pipeline, script, and CI inspection.

## 1. Docker Compose & Container Security
- **Verified Positives:** Valid YAML (`docker-compose.yml`, `docker-compose.lab.yml`), all 7 published ports strictly bound to `127.0.0.1` (`3000`, `5000`, `8181`, `6653`, `9200`, `18080`, `5601`), explicit `mem_limit` on all 6 services, base `DRY_RUN` default isolated from `docker-compose.lab.yml`, non-root `USER sdnflow` + `HEALTHCHECK` in `backend/Dockerfile`, multi-stage Nginx build in `frontend/Dockerfile`.
- **Findings (Medium — Production Prerequisites / Do Not Break Lab):**
  - `onosproject/onos:2.7-latest` uses a floating tag (recommend digest pinning in production).
  - Compose service definitions lack `cap_drop: [ALL]` and `security_opt: [no-new-privileges:true]` (logged for production hardening under `AC-13`; untouched now since live Docker re-validation is `BLOCKED`).

## 2. ELK 8.15 & Telemetry Collector Pipeline
- **Logstash (`infrastructure/logstash/pipeline/01-sdnflowguard.conf`):** Deterministic SHA-256 `fingerprint` fallback + `document_id => "%{event_id}"` ensures idempotent retries without duplicate docs; parses `observed_at_utc`/`detected_at_utc` into `@timestamp`.
- **Collector (`backend/collectors/onos_port_elk_collector.py`):** Single-instance lock (`msvcrt`/`fcntl`), monotonic counter-reset protection, exponential backoff, bounded 200-event queue, explicit `[OVERFLOW_DROP]` + `dropped_events_total` telemetry via `/api/collector-status`.

## 3. Configuration Drift, CI & Scripts
- **`.env.example` Drift (Medium — Fix in P4):** 16 active `SDNFLOW_*` runtime variables referenced in backend/compose (`SDNFLOW_DETECTOR_*`, `SDNFLOW_TELEMETRY_*`, `SDNFLOW_DOCKER_*`, `SDNFLOW_LAB_*`, `SDNFLOW_LOGSTASH_URL`, `SDNFLOW_KIBANA_*`, `SDNFLOW_ONOS_HOST`) are missing from `.env.example`.
- **CI Workflow (`.github/workflows/sdn_flowguard_ci.yml` — High/Medium, Fix in P2/P3):**
  - `Verify README Evidence Links` currently fails on logo `width="260"` (fixed in P2/P5).
  - Backend unittest step omits `-t backend` (`python -B -m unittest discover -s backend/tests -t backend -v` aligns with local execution).
  - Lacks Playwright E2E smoke job (added in P3).
- **PowerShell & WSL Scripts:** All 5 `scripts/*.ps1` files passed PowerShell AST parsing (`0` syntax errors); WSL2/Mininet/OVS OpenFlow 1.3 runtime remains `BLOCKED` in this offline audit pass.
- **Workspace Clutter (Fix in P4/P6):** Found `40` `__pycache__` directories, `1` `.pytest_cache`, and `frontend/build` on disk.
