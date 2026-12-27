import { useState } from 'react';

import { useDemoSession } from '../context/DemoSessionContext';

export function AuditLogsPage() {
  const { demoStatus, sessionToken } = useDemoSession();
  const [refreshMessage, setRefreshMessage] = useState<string | null>(null);

  const handleRefreshPlaceholder = () => {
    setRefreshMessage(
      'Sesi demo aktif terverifikasi. Tabel log kronologis permanen (Approve, MANUAL_OVERRIDE, Reject, Idempotency Key) hadir pada E2-S4.',
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border-subtle pb-4">
        <div>
          <h1
            className="text-2xl font-extrabold tracking-tight text-text-primary sm:text-[28px]"
            style={{ fontFamily: 'var(--font-display)' }}
          >
            Jejak Audit &amp; Keputusan Agen
          </h1>
          <p className="mt-1 text-sm text-text-secondary sm:text-base">
            Catatan kronologis otorisasi HITL, validasi Pre-Flight 12 jam, dan kunci idempotensi PO
            pemasok.
          </p>
        </div>

        <button
          type="button"
          onClick={handleRefreshPlaceholder}
          disabled={!demoStatus.session_active}
          className="ledger-focus-ring inline-flex min-h-11 cursor-pointer items-center justify-center rounded-md border border-border-strong bg-bg-card px-4 text-sm font-semibold text-text-primary transition-colors hover:bg-bg-subtle disabled:cursor-not-allowed disabled:bg-bg-inset disabled:text-text-muted lg:min-h-10"
        >
          Segarkan Jejak Audit
        </button>
      </div>

      {refreshMessage && (
        <div className="ledger-panel border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          {refreshMessage}
        </div>
      )}

      <section className="ledger-card border border-border-subtle bg-bg-card p-6">
        <h2
          className="text-lg font-bold text-text-primary"
          style={{ fontFamily: 'var(--font-display)' }}
        >
          Status Pencatatan Sesi
        </h2>
        <dl className="mt-3 divide-y divide-border-subtle text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 py-2.5">
            <dt className="text-text-secondary">Mode Akses</dt>
            <dd className="font-semibold text-text-primary">
              {demoStatus.session_active ? 'Sesi Demo Aktif' : 'Read-Only Preview'}
            </dd>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 py-2.5">
            <dt className="text-text-secondary">Token Sesi</dt>
            <dd className="font-mono text-xs text-text-primary">
              {sessionToken ?? 'Belum diaktifkan'}
            </dd>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 py-2.5">
            <dt className="text-text-secondary">Jatah Run Sesi / Harian</dt>
            <dd className="ledger-tabular font-mono text-xs font-semibold text-text-primary">
              {demoStatus.session_runs_used}/{demoStatus.session_runs_limit} sesi ·{' '}
              {demoStatus.daily_runs_used}/{demoStatus.daily_runs_limit} harian
            </dd>
          </div>
        </dl>
      </section>
    </div>
  );
}
