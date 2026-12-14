import { test, expect } from '@playwright/test';
test('production image serves the app, API, security headers and readiness', async ({ page, request }) => {
  const response = await page.goto('/');
  expect(response?.headers()['content-security-policy']).toContain("default-src 'self'");
  expect(response?.headers()['x-content-type-options']).toBe('nosniff');
  expect(response?.headers()['x-frame-options']).toBe('DENY');
  expect(response?.headers()['referrer-policy']).toBe('no-referrer');
  await expect(page.getByRole('heading', { name: 'Starter' })).toBeVisible();
  await expect(page.getByRole('status')).toContainText('Connected');
  expect((await request.get('/readyz')).status()).toBe(200);
  const info = await request.get('/api/info');
  expect(info.status()).toBe(200);
  expect(info.headers()['x-app-version']).toBeTruthy();
  expect(info.headers()['cache-control']).toBe('no-store');
  expect((await request.get('/api/missing')).status()).toBe(404);
  expect((await request.get('/favicon.svg')).headers()['content-type']).toContain('image/svg+xml');
  await page.goto('/nested/navigation');
  await expect(page.getByRole('status')).toContainText('Connected');
});
