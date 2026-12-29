import { useCallback, useEffect, useState } from 'react';

import { fetchHealth, getApiBaseUrl, isMockApiEnabled } from './lib/api';
import CommandCenterPage from './pages/CommandCenterPage';
import type { HealthCheckKind, HealthCheckResult } from './types/api';

type ConnectionState =
  | { status: 'loading' }
  | { status: 'ready'; result: HealthCheckResult };

const STATUS_BADGE_MAP: Record<
  HealthCheckKind,
  { label: string; badgeClass: string; panelClass: string }
> = {
  connected: {
    label: 'CONNECTED',
    badgeClass: 'badge-safe',
    panelClass: 'bg-emerald-50 border-emerald-200 text-emerald-700',
  },
  degraded: {
    label: 'DEGRADED',
    badgeClass: 'badge-pending',
    panelClass: 'bg-amber-50 border-amber-200 text-amber-700',
  },
  timeout: {
    label: 'TIMEOUT',
    badgeClass: 'badge-override',
    panelClass: 'bg-danger-50 border-danger-200 text-danger-700',
  },
  offline: {
    label: 'OFFLINE',
    badgeClass: 'badge-override',
    panelClass: 'bg-danger-50 border-danger-200 text-danger-700',
  },
};

export default function App() {
  const apiBaseUrl = getApiBaseUrl();
  const mockMode = isMockApiEnabled();
  const [localDemoActive, setLocalDemoActive] = useState(false);
  const [connection, setConnection] = useState<ConnectionState>({
    status: 'loading',
  });

  const runHealthCheck = useCallback(async () => {
    setConnection({ status: 'loading' });
    const result = await fetchHealth(apiBaseUrl);
    setConnection({ status: 'ready', result });
  }, [apiBaseUrl]);

  useEffect(() => {
    void runHealthCheck();
  }, [runHealthCheck]);

  const isLoading = connection.status === 'loading';
  const activeResult = connection.status === 'ready' ? connection.result : null;
  const activeStyle = activeResult ? STATUS_BADGE_MAP[activeResult.kind] : null;

  return (
    <main className="min-h-screen bg-bg-canvas px-4 py-6 text-text-primary sm:px-6 lg:py-8">
      <div className="mx-auto max-w-7xl space-y-6">
        {mockMode && (
          <div className="ledger-panel flex flex-wrap items-center justify-between gap-3 border border-info-200 bg-info-50 px-4 py-2.5 text-xs text-info-700">
            <span className="font-semibold">
              Mode Mock Lokal Aktif — khusus development sebelum integrasi E1-S2 &amp; E1-S3.
            </span>
            <label className="inline-flex cursor-pointer items-center gap-2 font-medium">
              <input
                type="checkbox"
                checked={localDemoActive}
                onChange={(event) => setLocalDemoActive(event.target.checked)}
                className="ledger-focus-ring h-4 w-4 accent-emerald-600"
              />
              Simulasikan Sesi Demo Aktif
            </label>
          </div>
        )}

        <CommandCenterPage
          baseUrl={apiBaseUrl}
          demoSessionActive={mockMode ? localDemoActive : false}
          demoSessionToken={mockMode && localDemoActive ? 'local-mock-session' : null}
        />

        <footer
          aria-live="polite"
          aria-label="Status Koneksi Layanan"
          className="ledger-card border border-border-subtle bg-bg-card px-4 py-3"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex min-w-0 flex-wrap items-center gap-2.5 text-xs">
              <span className="font-semibold text-text-primary">Status Koneksi</span>
              {isLoading ? (
                <span className="inline-flex items-center rounded-full border border-border-strong bg-bg-inset px-2.5 py-0.5 font-semibold text-text-secondary">
                  MEMERIKSA
                </span>
              ) : (
                activeStyle && (
                  <span
                    className={`inline-flex items-center rounded-full border px-2.5 py-0.5 font-semibold ${activeStyle.badgeClass}`}
                  >
                    {activeStyle.label}
                  </span>
                )
              )}

              <span className="font-mono text-text-muted">
                {apiBaseUrl}/api/health
              </span>

              {isLoading ? (
                <span className="text-text-secondary">
                  Memeriksa koneksi backend dan database...
                </span>
              ) : (
                activeResult &&
                activeStyle && (
                  <span
                    className={`ledger-panel border px-2.5 py-0.5 font-medium ${activeStyle.panelClass}`}
                  >
                    {activeResult.message}
                  </span>
                )
              )}

              {activeResult && (
                <span className="ledger-tabular font-mono text-text-muted">
                  Waktu cek: {activeResult.checkedAt}
                  {activeResult.data
                    ? ` · API: ${activeResult.data.status} · DB: ${activeResult.data.database}`
                    : ''}
                </span>
              )}
            </div>

            <button
              type="button"
              onClick={() => void runHealthCheck()}
              disabled={isLoading}
              className="ledger-btn ledger-focus-ring inline-flex cursor-pointer items-center justify-center bg-emerald-600 px-3 text-xs font-semibold text-text-inverse transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              Coba Hubungkan Ulang
            </button>
          </div>
        </footer>
      </div>
    </main>
  );
}
