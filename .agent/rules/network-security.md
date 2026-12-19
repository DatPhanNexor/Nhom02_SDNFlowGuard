---
trigger: always_on
description: Defense-in-depth, OWASP API Security, and fail-closed enforcement guardrails
---

# Network Security & Safety Gate Rules
- Enforce fail-closed behavior for all state-changing SDN operations (`block`, `allow`, `unblock`, `rate-limit`, `redirect`, `rollback`, flow-history deletion).
- Never bypass `SafetyGate` (`backend/sdnflowguard/domain/policies/safety_gate.py`). Protected infrastructure (gateway `10.0.0.254`, controller, ELK, DNS `8.8.8.8`/`1.1.1.1`, loopback, multicast, unspecified, default route) must always return `403 REJECTED_BY_SAFETY_GATE`.
- Manual live enforcement (`MANUAL_APPROVAL` and `ACTIVE_ENFORCEMENT`) requires verified server-side operator authentication (`is_operator_authenticated`) unless explicitly running in a documented isolated lab override profile (`SDNFLOW_ALLOW_LAB_UNAUTHENTICATED_ENFORCEMENT=true`).
- Never store API keys in frontend bundles (`frontend/src/`). Use runtime headers or authenticated proxy/session.
- Restrict testing/defensive traffic strictly to authorized isolated lab networks (Mininet/OVS).
