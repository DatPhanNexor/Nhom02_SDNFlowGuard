---
name: docker-devsecops
description: >-
  Harden Docker Compose stacks with least-privilege profiles, healthchecks, pinned tags, and safe recovery. Use when updating Dockerfiles, `docker-compose.yml`, `docker-compose.lab.yml`, or deployment scripts.
---

# Skill: docker-devsecops

## Objective
Harden Docker Compose stacks with least-privilege profiles, healthchecks, pinned tags, and safe recovery.

## Activation Trigger
Use when updating Dockerfiles, `docker-compose.yml`, `docker-compose.lab.yml`, or deployment scripts.

## Procedure
1. Keep base `docker-compose.yml` fail-safe (`DRY_RUN`, localhost ports, memory limits, healthchecks).
2. Separate lab active-enforcement overrides into `docker-compose.lab.yml`.
3. Preserve persistent volumes and use local cache (`--pull never`) when offline/quota-limited.
4. Validate with `docker compose config --quiet`.

## Guardrails
Never run `docker compose down -v`, `docker prune`, or expose internal services publicly.

## Workspace Tools & Targets
- docker-compose.yml, docker-compose.lab.yml, backend/Dockerfile, frontend/Dockerfile

## Official References
- Docker Compose Specification; CIS Docker Benchmark

## Acceptance Criteria
- All 6 containers healthy and `docker compose config --quiet` exits 0.
