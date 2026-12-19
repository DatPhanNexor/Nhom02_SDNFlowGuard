# P1b — Root Cause & Edge-Case Audit

**Skills & Workflows applied:** `incident-investigation`, `automated-testing`, `network-evidence-correlation`, `tcp-ip-network-analysis`  
**Method:** Every finding below is backed by executed test/command output (zero speculation).

## 1. Confirmed Active Failure (High — Fix in P2)
- **Failure:** `backend/tests/unit/test_readme_integrity.py::test_repository_links_and_layout_are_valid` and `scripts/verify_readme_screenshots.py` both exited non-zero in P0 (`131/132` backend tests).
- **Verified Root Cause:** `README.md` line 2 sets `<img src="screenshots/sdnflowguard-logo.png" alt="SDNFlowGuard Logo" width="260" />`, whereas `scripts/verify_readme_screenshots.py` enforces `180 <= width <= 200` for the logo.
- **Remediation:** Restore `width="190"` in `README.md` and re-run both `scripts/verify_readme_screenshots.py` and `test_readme_integrity.py`.

## 2. Verified Edge Cases & Historical Root Causes
- **SQLite Nullable `id` Deletion (`database.py`):** Verified fixed via `test_delete_flow_history_removes_legacy_rows_with_null_id` (`rowid`-based deletion + `cur.rowcount > 0` accounting).
- **OpenFlow 1.3 IP/MAC/CIDR Semantics (`flow_parser.py`, `safety_gate.py`):**
  - `parse_onos_flow()` strictly separates `ETH_SRC`/`ETH_DST` (L2 MAC) from `IPV4_SRC`/`IPV4_DST`/`IPV6_SRC`/`IPV6_DST` (L3 IP), preserving CIDR prefixes and never inferring IP from topology/ARP.
  - `SafetyGate` rejects loopback, multicast, unspecified (`0.0.0.0/0`, `::/0`), protected infrastructure (`10.0.0.254`, `8.8.8.8`, `1.1.1.1`), `test_only=True`, and overly broad prefixes (`IPv4 < /24`, `IPv6 < /64`).
- **Evidence Correlation & Spoofing Guardrails (`onos_host_evidence_correlator.py`, `source_ip_evidence_analyzer.py`):**
  - Self-tests pass (`4/4` CLI suites) covering multi-host port ambiguity, IP/MAC identity mismatch, disabled/missing ports, local-clock vs full-UTC metadata, and anti-auto-block (`OBSERVE` when uncorroborated).
- **ONOS/ELK Offline Resilience (`chatbot.py`, `topology.py`, `query_elastic.py`):**
  - Integration tests confirm `ConnectionError`/`Timeout` degrade cleanly to structured `OFFLINE`/`DEGRADED` JSON without HTTP 500 or raw tracebacks.
- **CI Test Discovery Parity (Medium — Fix in P2):** `.github/workflows/sdn_flowguard_ci.yml` line 52 runs `python -B -m unittest discover -s backend/tests -v` (omitting `-t backend`), while local tests run `-t backend` so `backend` package imports resolve identically across OSes. Adding `-t backend` + Playwright E2E job eliminates path-resolution drift.
- **Minor i18n Edge Case (Low):** `Chatbot.js` disclaimer footer renders Vietnamese copy when `EN` locale is active; `Reports.js` KPI card subtext says `DRY_RUN (Safety Gate Staged)` statically instead of reflecting runtime mode.
