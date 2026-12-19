---
trigger: always_on
description: No fabricated metrics, honest status labeling, and provenance tracking
---

# Real Data Integrity Rules
- Never fabricate telemetry, random counters, alert totals, IP attributions, or synthetic `ACTIVE`/`VERIFIED` states.
- Clearly distinguish `LIVE`, `HISTORICAL`, `TEST`, and `SAMPLE` provenance; `TEST` alerts must never trigger live enforcement.
- Distinguish `HEALTHY`, `NO_DATA`, `STALE`, `PARTIAL`, `OFFLINE`, and `QUERY_ERROR` in backend APIs and UI.
- Never assign `queried_ip` as `source.ip` in Elasticsearch results when the underlying document lacks explicit IP attribution.
- Keep timestamps UTC in SQLite/ES/API and render `Asia/Ho_Chi_Minh (UTC+7)` in UI/PDF.
