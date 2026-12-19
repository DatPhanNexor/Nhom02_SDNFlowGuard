// @ts-check
const fs = require('fs');
const { defineConfig } = require('@playwright/test');

const localChromePath = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const useLocalChrome = !process.env.CI && process.platform === 'win32' && fs.existsSync(localChromePath);

module.exports = defineConfig({
  testDir: './e2e',
  outputDir: './test-results',
  timeout: 45000,
  expect: { timeout: 10000 },
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  reporter: [
    ['list'],
    ['html', { open: 'never', outputFolder: 'playwright-report' }],
  ],
  use: {
    baseURL: 'http://127.0.0.1:3100',
    trace: 'retain-on-failure',
    ...(useLocalChrome ? { channel: 'chrome' } : {}),
  },
  projects: [
    {
      name: 'desktop',
      use: { viewport: { width: 1280, height: 800 } },
    },
    {
      name: 'mobile',
      use: { viewport: { width: 390, height: 844 }, hasTouch: true },
    },
  ],
  webServer: {
    command: 'npm start',
    url: 'http://127.0.0.1:3100',
    reuseExistingServer: !process.env.CI,
    timeout: 120000,
    env: {
      ...process.env,
      BROWSER: 'none',
      PORT: '3100',
      REACT_APP_API_BASE_URL: 'http://127.0.0.1:5000',
    },
  },
});
