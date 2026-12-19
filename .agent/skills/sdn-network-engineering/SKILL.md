---
name: sdn-network-engineering
description: >-
  Design, audit, and troubleshoot SDN control/data-plane architecture in SDNFlowGuard. Use when modifying controller-dataplane boundaries, topology handling, or SDN architecture.
---

# Skill: sdn-network-engineering

## Objective
Design, audit, and troubleshoot SDN control/data-plane architecture in SDNFlowGuard.

## Activation Trigger
Use when modifying controller-dataplane boundaries, topology handling, or SDN architecture.

## Procedure
1. Verify ONOS/OVS control channel (TCP 6653) and REST API (8181).
2. Enforce control-plane vs dataplane separation.
3. Validate topology discovery (switches, hosts, directed links).
4. Verify non-disruptive fail-safe recovery.

## Guardrails
Never blur controller state with historical SQLite state or fabricate topology counts.

## Workspace Tools & Targets
- manage.ps1, ONOS REST API, backend/app/topology.py

## Official References
- ONF SDN Architecture TR-521; ONOS 2.7 Architecture Guide

## Acceptance Criteria
- Live topology matches ONOS REST API with truthful online/offline state.
