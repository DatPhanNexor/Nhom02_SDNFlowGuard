---
name: api-security-owasp
description: >-
  Audit and remediate OWASP API Security Top 10 vulnerabilities across endpoints. Use when reviewing authentication, authorization, CORS, rate limiting, and validation.
---

# Skill: api-security-owasp

## Objective
Audit and remediate OWASP API Security Top 10 vulnerabilities across endpoints.

## Activation Trigger
Use when reviewing authentication, authorization, CORS, rate limiting, and validation.

## Procedure
1. Verify constant-time API key comparison (`hmac.compare_digest`).
2. Enforce strict IP/CIDR/DPID/port/date validation and bounded pagination.
3. Restrict CORS origins via env config instead of open wildcard in production.
4. Audit error payloads and headers for information leakage.

## Guardrails
Never allow unauthenticated mutations when API key is configured or in production profile.

## Workspace Tools & Targets
- backend/sdnflowguard/interfaces/http/security.py, backend/run.py

## Official References
- OWASP API Security Top 10 (2023); OWASP ASVS

## Acceptance Criteria
- Unauthenticated and malformed requests are rejected cleanly with 400/401/403.
