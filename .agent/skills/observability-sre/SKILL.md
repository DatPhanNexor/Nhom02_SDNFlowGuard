---
name: observability-sre
description: >-
  Measure latency, freshness, ingestion lag, resource usage, and graceful degradation across services. Use when benchmarking performance, inspecting healthchecks, or troubleshooting outages.
---

# Skill: observability-sre

## Objective
Measure latency, freshness, ingestion lag, resource usage, and graceful degradation across services.

## Activation Trigger
Use when benchmarking performance, inspecting healthchecks, or troubleshooting outages.

## Procedure
1. Measure API p50/p95/p99, ONOS poll time, ES lag, SQLite latency, and container CPU/RAM.
2. Verify bounded retry/backoff on ONOS/ELK outage.
3. Verify stale-data labeling when upstream goes offline.
4. Publish real measured metrics vs targets.

## Guardrails
Never extrapolate polling interval as end-to-end latency or hide degraded states.

## Workspace Tools & Targets
- .agent/scripts/benchmark_runtime.py, backend/app/service_stat.py

## Official References
- Google SRE Workbook; OpenTelemetry Concepts

## Acceptance Criteria
- Measured benchmark table recorded in `.agent/evals/BENCHMARK_BASELINE.md`.
