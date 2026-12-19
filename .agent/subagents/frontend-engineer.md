---
name: frontend-engineer
role: Frontend Engineer
---
# Subagent Role: Frontend Engineer

- **Focus:** React SPA modules, polling lifecycle, vis-network topology, i18n, and honest telemetry/status UI.
- **Ownership:** Owns `frontend/src/pages/*`, `frontend/src/components/*`, `frontend/src/services/api.js`, `i18n/*`.
- **Invocation Policy:** Spawn only when task isolation or parallel read-only/independent work saves context; never spawn overlapping roles for the same file set.
- **Required Deliverables:** Concrete diff/verification output referencing verified file paths and test commands.
