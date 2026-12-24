import { useCallback, useEffect, useState } from 'react';

import { fetchHealth, getApiBaseUrl } from './lib/api';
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
    <main className="min-h-screen bg-bg-canvas px-4 py-12 text-text-primary sm:px-6">
      <div className="mx-auto max-w-xl">
        <header className="mb-8">
          <p className="mb-2 inline-flex items-center rounded-full border border-border-subtle bg-bg-subtle px-3 py-1 text-xs font-semibold tracking-wide text-text-secondary">
            Warm Culinary Ledger
          </p>
          <h1
            className="text-3xl font-extrabold tracking-tight text-text-primary"
            style={{ fontFamily: 'var(--font-display)' }}
          >
            DerwiGo
          </h1>
          <p className="mt-2 text-base text-text-secondary">
            Pemantauan Stok &amp; Pengadaan Bahan Segar Multi-Cabang
          </p>
        </header>

        <section
          aria-live="polite"
          className="ledger-card border border-border-subtle bg-bg-card p-6"
        >
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border-subtle pb-4">
            <div>
              <h2
                className="text-lg font-bold text-text-primary"
                style={{ fontFamily: 'var(--font-display)' }}
              >
                Status Koneksi Layanan
              </h2>
              <p className="mt-1 font-mono text-xs text-text-muted">
                {apiBaseUrl}/api/health
              </p>
            </div>

            {isLoading ? (
              <span className="inline-flex items-center rounded-full border border-border-strong bg-bg-inset px-3 py-1 text-xs font-semibold text-text-secondary">
                MEMERIKSA
              </span>
            ) : (
              activeStyle && (
                <span
                  className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold ${activeStyle.badgeClass}`}
                >
                  {activeStyle.label}
                </span>
              )
            )}
          </div>

          <div className="mt-5 min-h-20">
            {isLoading ? (
              <div className="ledger-panel border border-border-subtle bg-bg-subtle px-4 py-4 text-sm text-text-secondary">
                Memeriksa koneksi backend dan database...
              </div>
            ) : (
              activeResult &&
              activeStyle && (
                <div
                  className={`ledger-panel border px-4 py-4 text-sm ${activeStyle.panelClass}`}
                >
                  <p className="font-medium">{activeResult.message}</p>
                  <dl className="ledger-tabular mt-3 flex flex-wrap gap-x-6 gap-y-1 text-xs text-text-secondary">
                    <div>
                      <dt className="inline font-semibold">Waktu cek: </dt>
                      <dd className="inline font-mono">{activeResult.checkedAt}</dd>
                    </div>
                    {activeResult.data && (
                      <>
                        <div>
                          <dt className="inline font-semibold">API: </dt>
                          <dd className="inline font-mono">
                            {activeResult.data.status}
                          </dd>
                        </div>
                        <div>
                          <dt className="inline font-semibold">DB: </dt>
                          <dd className="inline font-mono">
                            {activeResult.data.database}
                          </dd>
                        </div>
                      </>
                    )}
                  </dl>
                </div>
              )
            )}
          </div>

          <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs text-text-muted">
              Fondasi antarmuka siap digunakan untuk pengembangan navigasi 4 menu.
            </p>
            <button
              type="button"
              onClick={() => void runHealthCheck()}
              disabled={isLoading}
              className="ledger-btn ledger-focus-ring inline-flex cursor-pointer items-center justify-center bg-emerald-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              Coba Hubungkan Ulang
            </button>
          </div>
        </section>
      </div>
    </main>
  );
}
