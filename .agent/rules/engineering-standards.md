---
trigger: always_on
description: Core software engineering, readability, and zero-regression standards
---

# Engineering Standards
- Prefer minimal, root-cause fixes over rewrites; preserve existing public API contracts unless versioned or explicitly migrated.
- Keep Python clean (`scripts/verify_syntax.py`, PEP 8, explicit exception boundaries, no bare `except:`).
- Keep React clean (`eslint src --max-warnings=0`, bounded hooks/polling, proper abort cleanup).
- Never commit secrets, bytecode (`.pyc`), or temporary runtime artifacts outside designated paths.
- Update tests and documentation alongside behavioral changes.
