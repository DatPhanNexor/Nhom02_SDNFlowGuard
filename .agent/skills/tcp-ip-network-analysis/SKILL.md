---
name: tcp-ip-network-analysis
description: >-
  Analyze L2/L3/L4 packet headers, CIDR matching, ARP/ICMP/TCP/UDP semantics, and spoofing risks. Use when auditing IP/CIDR validation, packet evidence, or match criteria.
---

# Skill: tcp-ip-network-analysis

## Objective
Analyze L2/L3/L4 packet headers, CIDR matching, ARP/ICMP/TCP/UDP semantics, and spoofing risks.

## Activation Trigger
Use when auditing IP/CIDR validation, packet evidence, or match criteria.

## Procedure
1. Validate IPv4/IPv6 CIDR masks and overlap checks.
2. Separate L2 MAC from L3 IP attribution.
3. Inspect asymmetric vs symmetric flood traffic signatures.
4. Assess spoofing and shared-link ambiguity.

## Guardrails
Never infer L3 IP from MAC/ARP cache into OpenFlow selectors or confuse byte totals with bps.

## Workspace Tools & Targets
- backend/app/flow_parser.py, backend/sdnflowguard/domain/policies/safety_gate.py

## Official References
- IETF RFC 791, RFC 792, RFC 793, RFC 768, RFC 4632

## Acceptance Criteria
- All IP/CIDR/port validators and match summaries preserve RFC semantics.
