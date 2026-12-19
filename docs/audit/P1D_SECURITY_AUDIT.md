# P1d — Security & OWASP API Audit

**Skills & Workflows applied:** `security-review`, `api-security-owasp`, `defensive-policy-engineering`, `intrusion-detection`, `soc-siem-engineering`  
**Method:** AST route audit across `backend/run.py` + `routes.py`, secret regex scan, SafetyGate & auth inspection.

## 1. OWASP API Security Top 10 (2023) Posture
- **API1/API2/API5 (Auth & Authorization — PASS for Lab, Gap for Prod):**
  - AST verification confirmed **100% (12/12)** state-changing endpoints (`ignore`, `save-flows`, `DELETE /api/flows`, `POST /api/flows/delete`, `save-settings`, `block`, `allow`, `rate-limit`, `redirect`, `redirectHoney`, `unblock`, `defense/rollback`, plus `/webhook`) enforce fail-closed authentication (`require_operator_auth()` / `check_api_key()` using constant-time `hmac.compare_digest`), returning `403` when `SDNFLOW_API_KEY` is unset and `401` on invalid/missing key.
  - Remaining 5 `POST` endpoints (`chatbot`, `get-documents-by-ip`, `flows/retention-preview`, `elk/search`, `siem/normalize`) are strictly read-only queries/previews.
  - Server-derived identities (`"Admin"`, `"AuthenticatedOperator"`) override client-supplied role fields.
- **API3/API8 (Validation & Misconfiguration — PASS):**
  - Strict IPv4/IPv6/CIDR/DPID/port/date validators reject malformed payloads with HTTP `400`; CORS origins default to localhost origins and are configurable via `SDNFLOW_CORS_ORIGINS` (no open wildcard in production).
  - Secret scan across repo source (`SECRET_SCAN`) returned **`0` hits**; frontend stores session operator key strictly in `sessionStorage` (`type="password"`), never in source/bundle/`localStorage`.
- **API4 (Unrestricted Resource Consumption — Medium Residual Risk, Documented):**
  - No HTTP rate-limiting middleware (e.g., per-IP request throttling) guards read-only `POST /api/chatbot`, `POST /api/elk/search`, or auth attempts. Not adding runtime pip dependencies per release scope; explicitly tracked as a production prerequisite alongside `AC-13`.

## 2. SafetyGate, Intrusion Detection & SIEM Integrity
- **SafetyGate (`safety_gate.py`):** Default mode is fail-safe `DRY_RUN`; protected infrastructure (`10.0.0.254`, `8.8.8.8`, `1.1.1.1`, loopback, multicast, unspecified, default routes), oversized CIDRs (`IPv4 < /24`, `IPv6 < /64`), and `test_only=True` alerts are unconditionally rejected with `403 REJECTED_BY_SAFETY_GATE`.
- **Intrusion Detection & SIEM:** Multi-window baseline + consecutive-sample + cooldown hysteresis prevents single-spike flapping; port-counter-only alerts remain `SUSPECTED_PORT_ANOMALY` (`OBSERVE`) without auto-blocking; ES queries never fabricate `source.ip` from query inputs; `LIVE`/`HISTORICAL`/`TEST`/`SAMPLE` provenance and UTC→`UTC+7` formatting remain consistent across API, UI, and PDF.
- **Production Blockers (`AC-13 BLOCKED`):** TLS termination, OIDC/JWT multi-user RBAC (replacing shared session API key), Elasticsearch X-Pack auth/TLS, rotated ONOS credentials, and L2 anti-spoofing (DHCP snooping/802.1X) remain mandatory before production deployment.
