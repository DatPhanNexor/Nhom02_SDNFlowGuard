---
description: Execute authorized Safety-Gate-controlled enforcement and dataplane verification
---

# Workflow: Defensive Enforcement & Rollback
1. Verify defense mode (`DRY_RUN` / `MANUAL_APPROVAL` / `ACTIVE_ENFORCEMENT`) and operator authentication (`X-SDNFlow-API-Key`).
2. Run pre-flight `/api/defense/safety-check` confirming target is non-infrastructure and evidence/approval conditions hold.
3. Submit enforcement action (`block`, `allow`, `rate-limit`, `redirect`) and inspect `verification_status` (`RULE_INSTALLED` vs `FAILED`).
4. In authorized lab only, verify dataplane effect independently (e.g., controlled host ping/counter observation).
5. Execute `/api/defense/rollback` or `/api/unblock`, verify `ROLLBACK_VERIFIED` on ONOS, and confirm traffic recovery + SQLite audit record.
