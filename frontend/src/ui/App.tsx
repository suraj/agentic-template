import { useEffect, useState } from 'react';
import { APP_VERSION_MISMATCH_EVENT, getInfo, type AppInfo } from '../core/api';

export function App() {
  const [info, setInfo] = useState<AppInfo>();
  const [error, setError] = useState(false);
  const [updateNotice, setUpdateNotice] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    const onVersionMismatch = (event: Event) => {
      const message = event instanceof CustomEvent && typeof event.detail === 'string'
        ? event.detail
        : 'A newer version of this application is available. Reload to continue.';
      setUpdateNotice(message);
    };
    window.addEventListener(APP_VERSION_MISMATCH_EVENT, onVersionMismatch);
    getInfo().then(value => { if (active) setInfo(value); }).catch(() => { if (active) setError(true); });
    return () => {
      active = false;
      window.removeEventListener(APP_VERSION_MISMATCH_EVENT, onVersionMismatch);
    };
  }, []);
  return <main><p className="eyebrow">APPLICATION STARTER</p>
    <h1>{info?.name ?? 'Starter'}</h1>
    <p>Your project starts here.</p>
    <p role="status">{error ? 'Unable to connect to the application.' : info ? `Connected · ${info.version}` : 'Connecting…'}</p>
    {updateNotice ? <p role="alert">{updateNotice}</p> : null}
  </main>;
}
