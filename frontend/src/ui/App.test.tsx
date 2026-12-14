// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { apiFetch, resetAppVersionTracking } from '../core/api';
import { App } from './App';
afterEach(() => { cleanup(); resetAppVersionTracking(); vi.unstubAllGlobals(); });
it('shows application identity returned by the API', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
    ok: true,
    headers: new Headers({ 'X-App-Version': 'v0.1.0' }),
    json: async () => ({ name: 'Example', version: 'v0.1.0' }),
  }));
  render(<App />);
  expect(await screen.findByRole('heading', { name: 'Example' })).toBeTruthy();
  expect(screen.getByRole('status').textContent).toContain('v0.1.0');
  expect(screen.queryByRole('alert')).toBeNull();
});
it('shows a useful failure state', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false }));
  render(<App />);
  expect(await screen.findByText('Unable to connect to the application.')).toBeTruthy();
});
it('notifies the user when the backend version changes across API responses', async () => {
  const fetchMock = vi.fn()
    .mockResolvedValueOnce({
      ok: true,
      headers: new Headers({ 'X-App-Version': 'v0.1.0' }),
      json: async () => ({ name: 'Example', version: 'v0.1.0' }),
    })
    .mockResolvedValueOnce({
      ok: true,
      headers: new Headers({ 'X-App-Version': 'v0.2.0' }),
      json: async () => ({ name: 'Example', version: 'v0.2.0' }),
    });
  vi.stubGlobal('fetch', fetchMock);
  render(<App />);
  expect(await screen.findByRole('heading', { name: 'Example' })).toBeTruthy();
  await apiFetch('/info');
  expect((await screen.findByRole('alert')).textContent).toContain('newer version');
});
