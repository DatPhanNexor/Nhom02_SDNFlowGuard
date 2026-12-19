// @ts-check
const { test, expect } = require('@playwright/test');
const { installApiMocks } = require('./mockApi');

const ROUTES = [
  { path: '/', name: 'Dashboard', expectedPattern: /Dashboard|Tổng quan hệ thống/i },
  { path: '/traffic-overview', name: 'TrafficOverview', expectedPattern: /Traffic Overview|Giám sát lưu lượng|Tổng quan lưu lượng/i },
  { path: '/anomaly-detection', name: 'AnomalyDetection', expectedPattern: /Anomaly Detection|Phát hiện bất thường/i },
  { path: '/decision-logs', name: 'DecisionLogs', expectedPattern: /Decision|Nhật ký quyết định/i },
  { path: '/manual-traffic-control', name: 'ManualTrafficControl', expectedPattern: /Manual Traffic Control|Điều khiển lưu lượng/i },
  { path: '/reports', name: 'Reports', expectedPattern: /Reports|Báo cáo/i },
  { path: '/system-settings', name: 'SystemSettings', expectedPattern: /System Settings|Cấu hình hệ thống/i },
];

test.describe('SDNFlowGuard Offline Smoke Suite (Mocked API)', () => {
  test('renders all 7 core views cleanly with DRY_RUN SafetyGate and zero errors', async ({ page }) => {
    const consoleErrors = [];
    const pageErrors = [];
    const failedRequests = [];
    const badResponses = [];

    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });
    page.on('pageerror', (err) => pageErrors.push(String(err)));
    page.on('requestfailed', (req) => {
      const failure = req.failure()?.errorText || '';
      if (!failure.includes('ERR_ABORTED')) {
        failedRequests.push(`${req.method()} ${req.url()} (${failure})`);
      }
    });
    page.on('response', (res) => {
      if (res.status() >= 400) {
        badResponses.push(`${res.status()} ${res.url()}`);
      }
    });

    const { enforcementCalls } = await installApiMocks(page);

    for (const route of ROUTES) {
      await page.goto(route.path, { waitUntil: 'domcontentloaded' });
      await page.waitForLoadState('networkidle');

      const bodyText = await page.evaluate(() => document.body.innerText.trim());
      expect(bodyText.length, `${route.name} must not render blank`).toBeGreaterThan(40);
      expect(bodyText, `${route.name} expected heading`).toMatch(route.expectedPattern);

      if (route.path === '/manual-traffic-control') {
        expect(bodyText).toMatch(/DRY_RUN/i);
        expect(bodyText).toMatch(/Safety Gate/i);
      }
    }

    // Verify /traffic alias redirects cleanly to /traffic-overview
    await page.goto('/traffic', { waitUntil: 'domcontentloaded' });
    await expect(page).toHaveURL(/\/traffic-overview$/);

    expect(enforcementCalls, 'Smoke suite must never trigger live enforcement API calls').toEqual([]);
    expect(consoleErrors, 'No console errors allowed').toEqual([]);
    expect(pageErrors, 'No uncaught page errors allowed').toEqual([]);
    expect(failedRequests, 'No failed network requests allowed').toEqual([]);
    expect(badResponses, 'No HTTP >= 400 responses allowed').toEqual([]);
  });

  test('switches language (VI <-> EN) and theme (Light <-> Dark) without errors', async ({ page }) => {
    const consoleErrors = [];
    const pageErrors = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });
    page.on('pageerror', (err) => pageErrors.push(String(err)));

    await installApiMocks(page);
    await page.goto('/system-settings', { waitUntil: 'domcontentloaded' });
    await page.waitForLoadState('networkidle');

    // Language switch: EN -> VI -> EN
    const enBtn = page.locator('.sdn-lang-switcher button[title="English"]');
    const viBtn = page.locator('.sdn-lang-switcher button[title^="Tiếng Việt"]');
    await enBtn.click();
    await expect(page.locator('h2')).toContainText('System Settings');
    await viBtn.click();
    await expect(page.locator('h2')).toContainText('Cấu hình hệ thống');
    await enBtn.click();
    await expect(page.locator('h2')).toContainText('System Settings');

    // Theme switch: Dark -> Light
    const themeRadios = page.locator('[role="radiogroup"] button[role="radio"]');
    await expect(themeRadios).toHaveCount(3);
    await themeRadios.nth(1).click(); // Dark
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
    await themeRadios.nth(0).click(); // Light
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
  });
});
