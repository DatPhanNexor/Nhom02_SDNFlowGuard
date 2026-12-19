---
name: performance-profiling
description: >-
  Profile and optimize SQLite queries, API serialization, polling overhead, and React re-renders. Use when investigating slow queries, high CPU/RAM, or UI lag.
---

# Skill: performance-profiling

## Objective
Profile and optimize SQLite queries, API serialization, polling overhead, and React re-renders.

## Activation Trigger
Use when investigating slow queries, high CPU/RAM, or UI lag.

## Procedure
1. Measure before optimizing (baseline p50/p95/p99).
2. Add targeted SQLite indexes for filter/sort/pagination queries.
3. Deduplicate frontend polling and topology redraws.
4. Re-measure after optimization to verify gain.

## Guardrails
Never trade correctness or data integrity for micro-optimizations.

## Workspace Tools & Targets
- .agent/scripts/benchmark_runtime.py, backend/app/database.py, frontend/src/pages/TrafficOverview.js

## Official References
- SQLite Query Planner Docs; React Profiler Docs

## Acceptance Criteria
- SQLite queries indexed, bounded pagination active, measurable latency verified.
