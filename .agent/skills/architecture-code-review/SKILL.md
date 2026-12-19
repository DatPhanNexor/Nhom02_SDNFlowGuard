---
name: architecture-code-review
description: >-
  Conduct principal-level code reviews focusing on correctness, invariants, failure modes, and maintainability. Use before merging or finalizing multi-module changes.
---

# Skill: architecture-code-review

## Objective
Conduct principal-level code reviews focusing on correctness, invariants, failure modes, and maintainability.

## Activation Trigger
Use before merging or finalizing multi-module changes.

## Procedure
1. Verify single source of truth across DB, API, and UI contracts.
2. Trace error paths, partial failures, restarts, and race conditions.
3. Check diff cleanliness (`git diff --check`, no unintended edits).
4. Verify evidence backs every claim.

## Guardrails
Never approve silent fallbacks, dual incompatible schemas, or unverified claims.

## Workspace Tools & Targets
- git diff, .agent/docs/ADR.md, .agent/evals/REGRESSION_CHECKLIST.md

## Official References
- Google Engineering Practices Code Review Guide

## Acceptance Criteria
- Zero unresolved Critical/High defects and clean regression audit.
