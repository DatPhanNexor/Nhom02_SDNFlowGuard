# SDNFlowGuard Threat Model (STRIDE + OWASP API Top 10)

| Threat / OWASP ID | Attack Vector | Mitigation in SDNFlowGuard | Residual Risk / Prod Requirement |
|---|---|---|---|
| API1/API2 Broken Auth | Unauthenticated POST to `/api/block`, `/api/flows/delete`, `/api/save-settings` | Constant-time `X-SDNFlow-API-Key` / Bearer validation via `is_operator_authenticated()` & `check_api_key()`; fail-closed in `MANUAL_APPROVAL`/`ACTIVE_ENFORCEMENT` | Production requires OIDC/JWT + RBAC + TLS reverse proxy |
| API3 Property Tampering | Client sends `dry_run: false` or `operator_approved: true` | Backend `SafetyGate` overrides client flags against `SDNFLOW_DEFENSE_MODE` and server-side auth | None in backend gate |
| Self-DoS / Controller Lockout | Blocking gateway (`10.0.0.254`), ONOS, ELK, DNS, or `/0` CIDR | `is_protected_ip()` CIDR overlap check (`403 REJECTED_BY_SAFETY_GATE`), blast-radius prefix check, cooldown | Tune protected CIDR env var (`SDNFLOW_ALLOWLIST_IPS`) per deployment |
| False Attribution / Spoofing | Auto-blocking victim or shared-port host from port PPS alone | Automated enforcement requires corroborated host/packet attribution (`source_ip_attributed` + `historical_alert_correlation_verified`), multi-host ambiguity check, `rx_pps` ingress + baseline hysteresis | Real networks require DHCP snooping / 802.1X / packet telemetry |
| SQLi / XSS / SSRF | Malformed IP, DPID, date range, or settings payload | Strict parameterized SQLite queries, `ipaddress` & regex validators, React JSX escaping, server-pinned ONOS/ELK URLs | Add WAF/rate-limiting proxy in production |
| Audit Tampering | Deleting flow history to hide actions | `DELETE /api/flows` never deletes `actions` and always writes an audit record | Forward audit logs to append-only SIEM in production |
| Secret Exposure | Hardcoded credentials or API key in frontend bundle | Env-driven secrets; zero keys in `frontend/src/`; `.env` gitignored | Replace lab ONOS/ES creds and enable ES X-Pack TLS/RBAC in production |
