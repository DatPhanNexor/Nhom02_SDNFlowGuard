---
name: network-evidence-correlation
description: >-
  Correlate packet captures, ONOS host attachments, switch ports, and UTC timestamps before attribution. Use when implementing or auditing Step 64 evidence correlation or host attribution.
---

# Skill: network-evidence-correlation

## Objective
Correlate packet captures, ONOS host attachments, switch ports, and UTC timestamps before attribution.

## Activation Trigger
Use when implementing or auditing Step 64 evidence correlation or host attribution.

## Procedure
1. Verify capture clock quality (full UTC date+tz vs local time-of-day).
2. Corroborate ingress port, observed MAC, and observed IP against ONOS host inventory.
3. Detect multi-host port ambiguity, IP/MAC mismatch, and stale host mobility.
4. Record explicit `attribution_status`.

## Guardrails
Never use current host attachment alone to claim certainty over historical traffic.

## Workspace Tools & Targets
- backend/defense/onos_host_evidence_correlator.py, backend/app/query_elastic.py

## Official References
- RFC 3227 (Evidence Collection); NIST SP 800-86

## Acceptance Criteria
- Ambiguous or uncorroborated evidence stays OBSERVE and never triggers automated blocking.
