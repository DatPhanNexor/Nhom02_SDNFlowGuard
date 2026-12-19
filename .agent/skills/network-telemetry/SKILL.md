---
name: network-telemetry
description: >-
  Engineer continuous ONOS port counter collection with counter-reset safety, backoff, and single-instance locking. Use when modifying port collectors, delta rate calculations, or telemetry schemas.
---

# Skill: network-telemetry

## Objective
Engineer continuous ONOS port counter collection with counter-reset safety, backoff, and single-instance locking.

## Activation Trigger
Use when modifying port collectors, delta rate calculations, or telemetry schemas.

## Procedure
1. Enforce single-instance lock file/coordination.
2. Compute RX/TX bps/pps strictly from positive counter deltas over monotonic intervals.
3. Handle counter resets cleanly (skip delta, re-baseline).
4. Attach deterministic `event_id` and bounded retry buffer.

## Guardrails
Never emit negative rates on counter reset or run duplicate collector instances.

## Workspace Tools & Targets
- backend/collectors/onos_port_elk_collector.py

## Official References
- ONOS Port Statistics API; RFC 2863 (IF-MIB counters)

## Acceptance Criteria
- Zero duplicate workers, accurate delta rates, bounded recovery across outages.
