export type AppInfo = { name: string; version: string };

export const APP_VERSION_MISMATCH_EVENT = 'app-version-mismatch';

let expectedAppVersion: string | null = null;

export function resetAppVersionTracking(): void {
  expectedAppVersion = null;
}

function trackAppVersion(response: Response): void {
  const serverVersion = response.headers?.get?.('X-App-Version');
  if (!serverVersion) return;
  if (expectedAppVersion === null) {
    expectedAppVersion = serverVersion;
  } else if (expectedAppVersion !== serverVersion) {
    window.dispatchEvent(
      new CustomEvent(APP_VERSION_MISMATCH_EVENT, {
        detail: 'A newer version of this application is available. Reload to continue.',
      }),
    );
  }
}

export async function apiFetch(path: string, options: RequestInit = {}): Promise<Response> {
  const headers = new Headers(options.headers);
  if (!headers.has('Accept')) headers.set('Accept', 'application/json');
  const response = await fetch(`/api${path}`, { ...options, headers });
  trackAppVersion(response);
  return response;
}

export async function getInfo(): Promise<AppInfo> {
  const response = await apiFetch('/info');
  if (!response.ok) throw new Error('Application unavailable');
  return response.json();
}
