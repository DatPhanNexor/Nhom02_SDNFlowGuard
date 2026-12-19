---
description: SDNFlowGuard workspace engineering rules adapter for Antigravity
---
# SDNFlowGuard Workspace Engineering Charter

This repository uses `.agent/` as the single source of truth for workspace rules, skills, workflows, subagents, evaluations, and architecture records.

## Mandatory Invariants
- Follow `.agent/rules/*.md` (read specific rule files on demand to respect context budget).
- Preserve source-of-truth boundaries: ONOS (live SDN state), OpenFlow/OVS (dataplane counters), Elasticsearch (telemetry & indexed alerts), SQLite (operational history, flow snapshots, audit trail).
- Store all timestamps in UTC ISO-8601 (`Z`); display `Asia/Ho_Chi_Minh (UTC+7)` (`dd/MM/yyyy HH:mm:ss UTC+7`) in UI/PDF.
- Fail closed on enforcement: never bypass Safety Gate, never trust client approval flags, never auto-block an IP solely from port counters without corroborated host/packet attribution, and never modify protected CIDRs/infrastructure IPs.
- Never fabricate telemetry, IP attributions, `ACTIVE`/`VERIFIED` statuses, or passing tests.
