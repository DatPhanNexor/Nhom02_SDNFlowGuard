---
name: react-frontend
description: >-
  Develop responsive, bilingual React 18 UI modules with clean polling, error states, and accessibility. Use when modifying React pages, components, styles, i18n, or Jest tests.
---

# Skill: react-frontend

## Objective
Develop responsive, bilingual React 18 UI modules with clean polling, error states, and accessibility.

## Activation Trigger
Use when modifying React pages, components, styles, i18n, or Jest tests.

## Procedure
1. Use `startPolling` with abort signals and visibility pause.
2. Refresh dependent views after mutations (`notifyActionsChanged`).
3. Render explicit loading, empty, stale, offline, and error states.
4. Keep `en.js` and `vi.js` keys synchronized.

## Guardrails
Never hardcode `ACTIVE`/`VERIFIED` fallbacks or store API keys in frontend source.

## Workspace Tools & Targets
- frontend/src/pages/, frontend/src/services/api.js, frontend/src/i18n/

## Official References
- React 18 Official Docs; Testing Library Docs

## Acceptance Criteria
- `eslint src --max-warnings=0`, Jest 100% pass, and `npm run build` succeeds.
