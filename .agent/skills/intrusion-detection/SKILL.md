---
name: intrusion-detection
description: >-
  Design multi-signal anomaly detection with rolling baselines, consecutive windows, confidence, cooldown, and hysteresis. Use when tuning or modifying anomaly detectors and alert classification.
---

# Skill: intrusion-detection

## Objective
Design multi-signal anomaly detection with rolling baselines, consecutive windows, confidence, cooldown, and hysteresis.

## Activation Trigger
Use when tuning or modifying anomaly detectors and alert classification.

## Procedure
1. Combine rolling baseline ratio + absolute rate + consecutive sample windows.
2. Apply cooldown/hysteresis to prevent alert flapping.
3. Score confidence and severity transparently.
4. Separate SUSPECTED anomaly from CORROBORATED incident.

## Guardrails
Never treat a single static PPS threshold as proof of attack or mix TEST alerts with LIVE alerts.

## Workspace Tools & Targets
- backend/collectors/sdn_auto_alert_monitor.py, backend/collectors/sdn_reliable_alert_monitor.py

## Official References
- NIST SP 800-94 (IDPS); MITRE ATT&CK Network Impact/Discovery

## Acceptance Criteria
- Normal lab traffic produces zero false alarms; sustained bursts emit deduplicated candidates.
