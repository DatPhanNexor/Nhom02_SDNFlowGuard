---
description: Audit repository structure, Git status, P0 defects, DB schema, and test baselines
---

# Workflow: Repository Audit
1. Check `git --no-pager status --short`, `git --no-pager diff --stat`, and branch HEAD.
2. Inspect `database/sdnflowguard.db` via `PRAGMA integrity_check`, `PRAGMA journal_mode`, and table schemas/row counts.
3. Verify `.agent/` rules, skills, and MCP schema using `python -B .agent/scripts/validate_workspace.py`.
4. Run baseline backend syntax (`scripts/verify_syntax.py backend`), backend tests, ESLint, and Jest.
5. Record findings and priorities in `.agent/docs/PROGRESS.md`.
