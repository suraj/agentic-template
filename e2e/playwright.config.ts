import { defineConfig } from '@playwright/test';
export default defineConfig({ testDir: '.', testMatch: '*.spec.ts', workers: 1,
  use: { baseURL: process.env.BASE_URL || 'http://web:8000', browserName: 'chromium', headless: true } });
