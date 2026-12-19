---
description: Diagnose ONOS, Mininet/OVS, OpenFlow 1.3, and ELK connectivity
---

# Workflow: Network Diagnostics
1. Run `.\scripts\manage.ps1 check` and `.\scripts\manage.ps1 status-topo`.
2. Query `/api/health`, `/api/service-status`, `/api/topology`, `/api/live-flows`, `/api/live-port-stats`.
3. Verify ONOS `/onos/v1/devices`, `/onos/v1/hosts`, `/onos/v1/links`, `/onos/v1/acl/rules`.
4. Verify Elasticsearch cluster health, `sdnflowguard-events-*` freshness, and Logstash pipeline stats.
5. Classify service state accurately (`HEALTHY`, `STALE`, `DEGRADED`, `OFFLINE`).
