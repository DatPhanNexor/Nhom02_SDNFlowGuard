---
name: elasticsearch-logstash-kibana
description: >-
  Configure and optimize ELK 8.15 ingestion pipelines, mappings, idempotent document IDs, and queries. Use when updating Logstash config, Elasticsearch queries, index templates, or Kibana sync.
---

# Skill: elasticsearch-logstash-kibana

## Objective
Configure and optimize ELK 8.15 ingestion pipelines, mappings, idempotent document IDs, and queries.

## Activation Trigger
Use when updating Logstash config, Elasticsearch queries, index templates, or Kibana sync.

## Procedure
1. Set deterministic `document_id => "%{event_id}"` in Logstash.
2. Enforce explicit mapping types (IP, date, keyword, numeric) via index template.
3. Paginate ES queries via `search_after` cursor instead of fixed small windows.
4. Surface `NO_DATA`/`STALE`/`OFFLINE`/`QUERY_ERROR` honestly.

## Guardrails
Never fabricate `source.ip` from query input or delete ES indices/volumes.

## Workspace Tools & Targets
- infrastructure/logstash/pipeline/01-sdnflowguard.conf, backend/app/query_elastic.py

## Official References
- Elastic 8.15 Elasticsearch, Logstash, and Kibana Official Docs

## Acceptance Criteria
- Zero duplicate docs on retry; ES queries match IP/MAC/switch/port/time-range reliably.
