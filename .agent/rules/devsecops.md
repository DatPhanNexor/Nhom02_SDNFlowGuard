---
trigger: model_decision
description: Container hardening, least privilege, and safe operations
---

# DevSecOps Rules
- Default `docker-compose.yml` to fail-safe `DRY_RUN`; keep lab-only active enforcement in a separate explicit override (`docker-compose.lab.yml`).
- Bind management/data ports to `127.0.0.1` in local/lab compose; never expose unauthenticated ONOS/ES/Kibana publicly.
- Pin verified container image tags and Python/Node dependencies; avoid `docker compose down -v`, `docker prune`, or unapproved image pulls.
- Maintain healthchecks, memory limits, persistent volumes, and clean container restarts.
