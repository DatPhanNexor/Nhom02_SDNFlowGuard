---
name: python-flask-backend
description: >-
  Build clean, resilient Flask APIs with input validation, structured logging, and background worker coordination. Use when editing `backend/run.py`, clean routes, or background threads.
---

# Skill: python-flask-backend

## Objective
Build clean, resilient Flask APIs with input validation, structured logging, and background worker coordination.

## Activation Trigger
Use when editing `backend/run.py`, clean routes, or background threads.

## Procedure
1. Validate request JSON/query params before business logic.
2. Return semantic HTTP status codes (400/401/403/404/502/503).
3. Guard background workers against duplicate threads and unhandled exceptions.
4. Log structured request IDs without secrets.

## Guardrails
Never return raw tracebacks or HTTP 200 on failed downstream calls.

## Workspace Tools & Targets
- backend/run.py, backend/sdnflowguard/interfaces/http/

## Official References
- Flask 3.x Official Documentation; Python 3.10 Standard Library Docs

## Acceptance Criteria
- All API contract and integration tests pass with zero unhandled 500s.
