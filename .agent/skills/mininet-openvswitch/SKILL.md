---
name: mininet-openvswitch
description: >-
  Operate and verify isolated Mininet/Open vSwitch OpenFlow 1.3 lab topologies in WSL2. Use when verifying lab connectivity, OVS bridges, or controlled defensive experiments.
---

# Skill: mininet-openvswitch

## Objective
Operate and verify isolated Mininet/Open vSwitch OpenFlow 1.3 lab topologies in WSL2.

## Activation Trigger
Use when verifying lab connectivity, OVS bridges, or controlled defensive experiments.

## Procedure
1. Inspect active Mininet/OVS processes without spawning overlapping topologies.
2. Verify OVS protocol OpenFlow13 and controller connection.
3. Run controlled traffic inside isolated Mininet namespaces only.
4. Restore clean dataplane state after tests.

## Guardrails
Never run tests against external networks or stack duplicate Mininet topologies over systemd service.

## Workspace Tools & Targets
- infrastructure/mininet/, scripts/manage.ps1, ovs-ofctl, mnexec

## Official References
- Open vSwitch Official Documentation; Mininet Documentation

## Acceptance Criteria
- 6 switches, 9 hosts, 10 links healthy and 0% baseline ping loss restored.
