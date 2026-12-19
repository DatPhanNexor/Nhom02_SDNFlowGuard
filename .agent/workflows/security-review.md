---
description: Audit OWASP API Security controls, auth boundaries, secrets, and Docker hardening
---

# Workflow: Security Review
1. Inspect `security.py`, `safety_gate.py`, and all state-changing Flask routes for API key / operator auth and input validation.
2. Verify zero secrets or API keys in `frontend/src/`, `.agent/`, and tracked configs.
3. Verify protected CIDR/IP rejection (`403 REJECTED_BY_SAFETY_GATE`) and client flag non-bypassability.
4. Check `docker-compose.yml` vs `docker-compose.lab.yml` defaults, localhost port binding, healthchecks, and memory caps.
