---
trigger: always_on
description: Mandatory verification gates and honest reporting
---

# Testing & Verification Rules
- Never weaken assertions, skip failing tests, or hardcode responses to make tests pass.
- Run targeted tests during iteration and full gates before delivery: `scripts/verify_syntax.py backend`, `unittest discover`, `eslint src --max-warnings=0`, `npm test -- --watchAll=false`, `npm run build`, `docker compose config --quiet`, `git diff --check`.
- Mark every acceptance criterion strictly as `PASS`, `FAIL`, `BLOCKED`, or `NOT_RUN` with concrete command evidence.
