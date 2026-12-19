---
name: openflow-onos-engineering
description: >-
  Engineer ONOS 2.7 REST integrations for flows, ACLs, meters, intents, and read-back verification. Use when changing ONOS flow parsing, ACL enforcement, meters, intents, or rollback.
---

# Skill: openflow-onos-engineering

## Objective
Engineer ONOS 2.7 REST integrations for flows, ACLs, meters, intents, and read-back verification.

## Activation Trigger
Use when changing ONOS flow parsing, ACL enforcement, meters, intents, or rollback.

## Procedure
1. Query `/onos/v1/flows`, `/acl/rules`, `/meters`, `/intents` with timeouts.
2. Use canonical `parse_onos_flow()` for selector/treatment decoding.
3. Prevent duplicate ACL rules and isolate app ownership.
4. Perform read-back verification after POST/DELETE.

## Guardrails
HTTP 200/201 from ONOS is not dataplane verification; never delete unrelated app rules.

## Workspace Tools & Targets
- backend/app/controller_actions.py, backend/app/flow_parser.py

## Official References
- ONF OpenFlow Switch Specification 1.3.5; ONOS 2.7 REST API Docs

## Acceptance Criteria
- Contract tests and read-back checks distinguish RULE_INSTALLED vs DATAPLANE_VERIFIED vs ROLLBACK_VERIFIED.
