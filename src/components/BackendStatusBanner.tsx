import { useEffect, useState } from 'react';
import { useLanguage } from '../locales';

type BackendState = 'checking' | 'ok' | 'down';

/**
 * Shows a banner until /api/health answers. The API process can take a while
 * to import, and a busy default port used to make this request miss it entirely.
 */
export function BackendStatusBanner() {
  const { t } = useLanguage();
  const [state, setState] = useState<BackendState>('checking');

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let attempts = 0;

    const tick = async () => {
      try {
        const res = await fetch('/api/health', { cache: 'no-store' });
        if (cancelled) return;
        if (res.ok) {
          setState('ok');
          return;
        }
      } catch {
        // proxy down or backend still booting
      }
      if (cancelled) return;
      attempts += 1;
      setState(attempts < 2 ? 'checking' : 'down');
      timer = setTimeout(tick, 2000);
    };

    tick();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, []);

  if (state === 'ok') return null;

  const checking = state === 'checking';
  return (
    <div
      role="status"
      style={{
        margin: '0.75rem auto 0',
        maxWidth: '960px',
        padding: '0.75rem 1rem',
        borderRadius: '8px',
        border: checking ? '1px solid rgba(56, 189, 248, 0.45)' : '1px solid rgba(251, 146, 60, 0.55)',
        background: checking ? 'rgba(56, 189, 248, 0.12)' : 'rgba(251, 146, 60, 0.12)',
        color: 'var(--text-primary, #f4f4f5)',
        fontFamily: 'var(--font-mono, ui-monospace, monospace)',
        fontSize: '0.82rem',
        lineHeight: 1.45,
        whiteSpace: 'pre-wrap',
      }}
    >
      {checking ? t.status.backendStarting : t.status.backendOffline}
    </div>
  );
}
