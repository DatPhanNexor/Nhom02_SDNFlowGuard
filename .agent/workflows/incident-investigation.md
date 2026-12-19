---
description: Investigate suspected anomalies with packet, host, and ELK evidence correlation
---

# Workflow: Incident Investigation
1. Query `GET /api/get-anomalies` and distinguish `LIVE` vs `HISTORICAL` vs `TEST` events.
2. Query `POST /api/get-documents-by-ip` and inspect `attribution_status` (`EXPLICIT_IP` vs `TOPOLOGY_CORRELATED_AT_QUERY_TIME`).
3. Review `/api/defense/evidence-correlation` (Step 64 packet/MAC/IP/ingress port/UTC clock quality).
4. Determine whether evidence supports `OBSERVE` (suspected) vs corroborated `INCIDENT`.
