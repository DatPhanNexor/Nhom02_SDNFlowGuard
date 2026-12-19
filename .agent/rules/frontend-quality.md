---
trigger: model_decision
description: React UI consistency, polling hygiene, i18n, and honest states
---

# Frontend Quality Rules
- Use shared helpers in `frontend/src/services/api.js` (`startPolling`, `formatVietnamTime`, `parseUtcTimestamp`, `actionStatus`, `notifyActionsChanged`).
- Prevent overlapping polls, race conditions, and state updates after unmount (`AbortController` / mounted refs).
- Display `N/A` or `UNKNOWN` for missing fields; never fall back missing flow states to `ACTIVE` or unverified actions to `VERIFIED`.
- Maintain full Vietnamese (`vi.js`) and English (`en.js`) i18n coverage, responsive layouts, and `eslint src --max-warnings=0`.
