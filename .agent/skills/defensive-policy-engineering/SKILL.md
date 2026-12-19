---
name: defensive-policy-engineering
description: >-
  Enforce Safety Gate policies, protected CIDRs, blast-radius limits, cooldowns, and rollback workflows. Use when modifying `safety_gate.py`, defense modes, or policy evaluation.
---

# Skill: defensive-policy-engineering

## Objective
Enforce Safety Gate policies, protected CIDRs, blast-radius limits, cooldowns, and rollback workflows.

## Activation Trigger
Use when modifying `safety_gate.py`, defense modes, or policy evaluation.

## Procedure
1. Enforce `DRY_RUN`, `MANUAL_APPROVAL`, `ACTIVE_ENFORCEMENT` semantics.
2. Reject protected IPs/CIDRs and overly broad prefixes.
3. Require server-side auth for live manual mutations and corroborated evidence for automated blocks.
4. Always attach an executable rollback plan.

## Guardrails
Never disable Safety Gate, never trust client approval flags, never auto-block TEST alerts.

## Workspace Tools & Targets
- backend/sdnflowguard/domain/policies/safety_gate.py, backend/sdnflowguard/application/use_cases.py

## Official References
- NIST SP 800-53 (SC-7, SI-4); Zero Trust Architecture NIST SP 800-207

## Acceptance Criteria
- All safety unit/integration tests pass with zero bypass paths.
