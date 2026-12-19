---
description: Run live runtime verification, performance benchmark, and acceptance sign-off
---

# Workflow: Release Verification
1. Validate 6 containers (`docker compose ps`), `.\scripts\manage.ps1 check`, and `status-topo`.
2. Run `backend\venv\Scripts\python.exe -B .agent\scripts\benchmark_runtime.py` to capture live p50/p95/p99 latency & freshness.
3. Verify SQLite integrity, ELK live ingestion, and PDF report consistency.
4. Update `.agent/evals/ACCEPTANCE_MATRIX.md` and `.agent/docs/FINAL_ENGINEERING_REPORT.md` with observed evidence.
