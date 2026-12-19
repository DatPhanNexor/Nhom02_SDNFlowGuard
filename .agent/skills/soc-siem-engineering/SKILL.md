---
name: soc-siem-engineering
description: >-
  Operate SOC alert triage, SIEM log normalization, audit reporting, and incident provenance tracking. Use when working on anomalies, decision logs, SIEM fixtures, or SOC reports/PDF.
---

# Skill: soc-siem-engineering

## Objective
Operate SOC alert triage, SIEM log normalization, audit reporting, and incident provenance tracking.

## Activation Trigger
Use when working on anomalies, decision logs, SIEM fixtures, or SOC reports/PDF.

## Procedure
1. Preserve `LIVE`/`HISTORICAL`/`TEST`/`SAMPLE` provenance end-to-end.
2. Normalize external SIEM logs into consistent fields.
3. Keep Preview tables, JSON APIs, and PDF exports 100% synchronized.
4. Format UTC storage to `Asia/Ho_Chi_Minh (UTC+7)`.

## Guardrails
Never re-timestamp historical records or count raw telemetry docs as confirmed attacks.

## Workspace Tools & Targets
- backend/app/report.py, backend/sdnflowguard/domain/services/siem_log_normalizer.py

## Official References
- Elastic Common Schema (ECS); NIST SP 800-61r2

## Acceptance Criteria
- Reports, KPIs, and PDFs match filtered SQLite records with truthful outcomes.
