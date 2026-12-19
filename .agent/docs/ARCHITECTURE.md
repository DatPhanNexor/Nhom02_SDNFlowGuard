# SDNFlowGuard Architecture

## System Data-Flow & Authoritative Boundaries
```mermaid
flowchart LR
  OVS["Mininet / OVS (OpenFlow 1.3)"] -->|OF 1.3| ONOS["ONOS 2.7 Controller"]
  ONOS -->|Port Stats + Hosts| COL["Port Telemetry Collector (5s, Single-Instance)"]
  COL -->|HTTP JSON + event_id| LS["Logstash 8.15 (Idempotent doc_id)"]
  LS -->|Bulk Index| ES["Elasticsearch 8.15 (sdnflowguard-events-*)"]
  ES --> KIB["Kibana 8.15"]
  ES -->|Cursor Pagination| DET["Anomaly Detector (Baseline + Consecutive + Cooldown)"]
  ONOS -->|Background Flow Sync| SYNC["Flow Snapshot Reconciler"]
  SYNC -->|Transactional Upsert + WAL| DB["SQLite (Unified Schema + Tombstones)"]
  DET -->|Live/Test Provenance| DB
  API["Flask Backend API + Safety Gate"] --> ONOS
  API --> ES
  API --> DB
  UI["React SPA + PDF Reports"] --> API
```

## Authoritative Data Boundaries
| Layer | Authoritative Responsibility | Prohibitions |
|---|---|---|
| ONOS 2.7 | Live switches, hosts, links, active flow rules, ACL/meters/intents | Never treated as long-term audit history |
| OpenFlow / OVS | Dataplane packet/byte counters, packet drop/forwarding verification | Port counters alone are not host attribution |
| Elasticsearch | Time-series telemetry, indexed anomaly candidates, forensic search | Never rewrite queried IP as unattributed `source.ip` |
| SQLite (WAL) | Flow snapshots (`first_seen`/`last_seen`/`REMOVED`), anomalies, policy audit, tombstones | Never `DELETE FROM flows` on snapshot sync |
| Flask Backend | Validation, normalization, correlation, Safety Gate, enforcement, PDF generation | Never trust client approval flags |
| React Frontend | Presentation of backend contracts (UTC -> `Asia/Ho_Chi_Minh UTC+7`) | Never fallback missing fields to `ACTIVE`/`VERIFIED` |
