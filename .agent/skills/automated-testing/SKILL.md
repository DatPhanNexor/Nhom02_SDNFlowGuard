---
name: automated-testing
description: >-
  Author and execute deterministic unit, integration, contract, safety, E2E, and frontend Jest tests. Use when adding regression coverage or running acceptance test gates.
---

# Skill: automated-testing

## Objective
Author and execute deterministic unit, integration, contract, safety, E2E, and frontend Jest tests.

## Activation Trigger
Use when adding regression coverage or running acceptance test gates.

## Procedure
1. Isolate external ONOS/ELK calls in unit/integration tests via mocks and temp DBs.
2. Cover migration preservation, upsert/tombstones, Safety Gate, attribution, and UI states.
3. Run full backend + frontend + syntax + lint + build suites.
4. Report exact pass/fail counts.

## Guardrails
Never weaken assertions, skip failing tests, or report unexecuted checks as PASS.

## Workspace Tools & Targets
- backend/tests/, frontend/src/__tests__/, scripts/verify_syntax.py

## Official References
- Python unittest Docs; Jest & React Testing Library Docs

## Acceptance Criteria
- 100% passing backend & frontend test suites with new regression cases verified.
