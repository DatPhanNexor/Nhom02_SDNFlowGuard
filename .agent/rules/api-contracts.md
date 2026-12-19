---
trigger: model_decision
description: REST API contract stability, HTTP status codes, and input validation
---

# API Contracts Rules
- Validate all IP, CIDR, MAC, DPID (`of:[0-9a-f]{16}`), port, rate, pagination, and date-range inputs at HTTP boundaries (`400` on invalid input, `401` on invalid API key, `403` on Safety Gate/authorization rejection, `404` on missing resource, `502`/`503` on controller/ELK failure).
- Never return HTTP `200` for controller failures or unexecuted mutations masquerading as success.
- Maintain backward compatibility for existing response keys while adding canonical fields (`bytes`, `packets`, `duration_seconds`, `state`, `output_ports`, `first_seen_utc`, `last_seen_utc`, `lifecycle_state`, `sync_status`).
- Never leak stack traces, credentials, or internal paths in HTTP responses.
