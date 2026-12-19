# SDNFlowGuard Principal Engineering Progress

- [x] P0 Baseline: Created `backup/pre-final` tag on `45576c7`, recorded SHA-256 baseline for `database/*.db*`, `.env`, `LICENSE`, and `30` PNG screenshots; confirmed P0 baseline failures (`README` logo width `260` -> `131/132` tests).
- [x] P1 5-Angle Audit (`docs/audit/P1A..P1E`): Applied all 20 `.agent/skills/` + workflows; documented backend layout overlap in `docs/architecture/CURRENT_ARCHITECTURE.md`; verified read-only SQLite query plans (`<0.2 ms` p95) and in-process Flask latency (`0.18–7.84 ms` p95) on temp DB copy.
- [x] P2 Root-Cause Fixes: Fixed `README.md` logo `width="190"` (`132/132` backend + `verify_readme_screenshots.py` PASS); added `-t backend` to CI unittest step; upgraded `frontend/src/index.js` to React 18 `createRoot`; guarded cleanup `AbortError` in `SecurityAlertsTable.js`.
- [x] P3 Playwright E2E: Added `@playwright/test` (`devDependency` only), `frontend/playwright.config.js` (`webServer` + desktop `1280×800` & mobile `390×844`), `frontend/e2e/mockApi.js` + `smoke.spec.js`, `npm run e2e`, and CI step — **4/4 PASS** (0 console/page/network errors, 0 live enforcement calls, `DRY_RUN` + `Safety Gate` verified).
- [x] P4 Cleanup & Deduplication: `git mv` 4 superseded docs (`DEMO_RUNBOOK.md`, `RUNBOOK_AND_DEMO_GUIDE.md`, `ENGINEERING_AUDIT.md`, `FINAL_V21_ENGINEERING_AUDIT.md`) to `docs/archive/` with `Superseded by` headers; updated `.gitignore` & `.env.example` (16 vars added); removed generated clutter (`__pycache__`, `.pytest_cache`, `build`, `playwright-report`, `test-results`).
- [x] P5 README Sync: Updated sections 10–12 with verified test/e2e numbers, executable commands, folder structure, archived links, and truthful Portfolio/Production limits (`verify_readme_screenshots.py` + `test_readme_integrity.py` 7/7 PASS).
- [x] P6 Final Gate: Full verification + E2E + SHA-256 hash parity + final cleanup of generated directories.

## Unresolved Upstream Toolchain Warnings (Documented — No Runtime Downgrade/Hack)
- `backend/venv`: `RequestsDependencyWarning` (`urllib3 2.2.2` / `chardet 7.7.0` version warning inside pre-installed venv).
- `frontend` (`react-scripts 5.0.1` / `@testing-library/react 13.4.0`): Node `fs.F_OK` / webpack-dev-server `onAfterSetupMiddleware` deprecation warnings, `Browserslist: caniuse-lite is outdated`, and Jest `ReactDOMTestUtils.act` deprecation warning inside RTL v13.
- Blocked / Not Re-run in Offline Pass: Docker/Compose runtime, ONOS/Mininet/OVS lab dataplane, physical mobile device, GitHub Actions online run, and enterprise production prerequisites (`AC-13 BLOCKED`).
