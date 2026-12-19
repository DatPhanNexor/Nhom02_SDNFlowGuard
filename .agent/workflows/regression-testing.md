---
description: Execute syntax, unit, safety, contract, E2E, ESLint, Jest, and build gates
---

# Workflow: Regression Testing
1. `backend\venv\Scripts\python.exe -B scripts\verify_syntax.py backend`
2. `backend\venv\Scripts\python.exe -B -m unittest discover -s backend/tests -t backend -p "test_*.py" -v`
3. `cd frontend && npx eslint src --max-warnings=0 && npm test -- --watchAll=false && npm run build`
4. `docker compose config --quiet` and `git --no-pager diff --check`
5. Verify zero `.pyc` files outside `backend\venv`.
