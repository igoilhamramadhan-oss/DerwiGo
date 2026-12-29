import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { useDemoSession } from '../context/DemoSessionContext';
import { fetchHealth, getApiBaseUrl } from '../lib/api';
import type { HealthCheckKind, HealthCheckResult } from '../types/api';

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

export function CommandPage() {
  const apiBaseUrl = getApiBaseUrl();
  const { demoStatus, role, selectedBranch, branchesState, retryBranches } =
    useDemoSession();

  const [connection, setConnection] = useState<ConnectionState>({
    status: 'loading',
  });
  const [simulationNote, setSimulationNote] = useState<string | null>(null);

  const runHealthCheck = useCallback(async () => {
    setConnection({ status: 'loading' });
    const result = await fetchHealth(apiBaseUrl);
    setConnection({ status: 'ready', result });
  }, [apiBaseUrl]);

  useEffect(() => {
    void runHealthCheck();
  }, [runHealthCheck]);

  const isLoadingHealth = connection.status === 'loading';
  const activeResult = connection.status === 'ready' ? connection.result : null;
  const activeStyle = activeResult ? STATUS_BADGE_MAP[activeResult.kind] : null;
  const canTriggerSimulation = demoStatus.session_active && role === 'MANAGER';

  const handleSimulationPreviewClick = () => {
    setSimulationNote(
      'Sesi demo aktif terverifikasi. Pemicu What-If Simulator dan aliran SSE 5 tool akan tersambung penuh pada E1-S4.',
    );
  };

  return (
    <div className="space-y-6">
      <div className="border-b border-border-subtle pb-4">
        <h1
          className="text-2xl font-extrabold tracking-tight text-text-primary sm:text-[28px]"
          style={{ fontFamily: 'var(--font-display)' }}
        >
          Layar Komando Operasional
        </h1>
        <p className="mt-1 max-w-3xl text-sm text-text-secondary sm:text-base">
          Pantau kesehatan stok 3 cabang, status layanan backend, dan pratinjau ruang simulasi
          What-If sebelum otorisasi pengadaan dijalankan.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section
          aria-live="polite"
          className="ledger-card border border-border-subtle bg-bg-card p-6 lg:col-span-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border-subtle pb-4">
            <div className="min-w-0">
              <h2
                className="text-lg font-bold text-text-primary"
                style={{ fontFamily: 'var(--font-display)' }}
              >
                Status Koneksi Layanan
              </h2>
              <p className="mt-1 truncate font-mono text-xs text-text-muted">
                {apiBaseUrl}/api/health
              </p>
            </div>

            {isLoadingHealth ? (
              <span className="inline-flex items-center rounded-sm border border-border-strong bg-bg-inset px-2.5 py-1 text-xs font-semibold text-text-secondary">
                MEMERIKSA
              </span>
            ) : (
              activeStyle && (
                <span
                  className={`inline-flex items-center rounded-sm border px-2.5 py-1 text-xs font-semibold ${activeStyle.badgeClass}`}
                >
                  {activeStyle.label}
                </span>
              )
            )}
          </div>

          <div className="mt-5 min-h-20">
            {isLoadingHealth ? (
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
                      <div>
                        <dt className="inline font-semibold">Database: </dt>
                        <dd className="inline font-mono">{activeResult.data.database}</dd>
                      </div>
                    )}
                  </dl>
                </div>
              )
            )}
          </div>

          <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs text-text-muted">
              Fondasi antarmuka siap digunakan untuk pemantauan multi-cabang.
            </p>
            <button
              type="button"
              onClick={() => void runHealthCheck()}
              disabled={isLoadingHealth}
              className="ledger-btn ledger-focus-ring inline-flex cursor-pointer items-center justify-center bg-emerald-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              Coba Hubungkan Ulang
            </button>
          </div>
        </section>

        <section className="ledger-card border border-border-subtle bg-bg-card lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border-subtle px-6 py-4">
            <div>
              <h2
                className="text-lg font-bold text-text-primary"
                style={{ fontFamily: 'var(--font-display)' }}
              >
                Catatan Cabang &amp; Ruang Simulasi
              </h2>
              <p className="text-xs text-text-secondary">
                {role === 'KITCHEN_HEAD' && selectedBranch
                  ? `Peran aktif sedang melihat sudut pandang Kepala Dapur ${selectedBranch.code}.`
                  : 'Daftar cabang aktif dari PostgreSQL Neon.'}
              </p>
            </div>

            <button
              type="button"
              onClick={handleSimulationPreviewClick}
              disabled={!canTriggerSimulation}
              className="ledger-focus-ring inline-flex min-h-11 cursor-pointer items-center justify-center rounded-md border border-emerald-700 bg-emerald-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:border-border-strong disabled:bg-bg-inset disabled:text-text-muted lg:min-h-10"
            >
              Jalankan Simulasi Lonjakan
            </button>
          </div>

          {!demoStatus.session_active && (
            <div className="border-b border-border-subtle bg-bg-subtle px-6 py-2.5 text-xs text-text-secondary">
              Kontrol simulasi dinonaktifkan pada mode pratinjau baca. Tekan{' '}
              <strong>Aktifkan Sesi Demo (1-Klik)</strong> di bilah atas untuk membuka akses.
            </div>
          )}

          {demoStatus.session_active && role === 'KITCHEN_HEAD' && (
            <div className="border-b border-border-subtle bg-amber-50 px-6 py-2.5 text-xs text-amber-700">
              Pemicu simulasi khusus untuk peran Manajer Operasional. Kembalikan Role Switcher ke
              Manajer Operasional untuk menjalankan skenario.
            </div>
          )}

          {simulationNote && (
            <div className="border-b border-emerald-200 bg-emerald-50 px-6 py-3 text-sm text-emerald-700">
              {simulationNote}
            </div>
          )}

          <div className="px-6 py-4">
            {branchesState.status === 'loading' && (
              <div className="space-y-3" aria-busy="true">
                <p className="text-sm text-text-secondary">
                  Memuat daftar cabang dan status layanan…
                </p>
                <div className="h-12 rounded-md bg-bg-inset" />
                <div className="h-12 rounded-md bg-bg-inset" />
                <div className="h-12 rounded-md bg-bg-inset" />
              </div>
            )}

            {branchesState.status === 'error' && (
              <div
                role="alert"
                className="ledger-panel border border-danger-200 bg-danger-50 p-4 text-sm text-danger-700"
              >
                <p className="font-medium">{branchesState.message}</p>
                <button
                  type="button"
                  onClick={() => void retryBranches()}
                  className="ledger-focus-ring mt-3 inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md border border-danger-600 bg-bg-card px-4 text-xs font-semibold text-danger-700 hover:bg-danger-50"
                >
                  Coba Lagi
                </button>
              </div>
            )}

            {branchesState.status === 'ready' && branchesState.items.length === 0 && (
              <div className="ledger-panel border border-border-subtle bg-bg-subtle p-4 text-sm text-text-secondary">
                Belum ada data cabang terdaftar. Jalankan seeder baseline untuk mengisi 3 cabang
                awal.
              </div>
            )}

            {branchesState.status === 'ready' && branchesState.items.length > 0 && (
              <ul className="divide-y divide-border-subtle">
                {branchesState.items.map((branch) => (
                  <li
                    key={branch.id}
                    className="flex flex-wrap items-center justify-between gap-3 py-3.5 first:pt-1 last:pb-1"
                  >
                    <div className="flex min-w-0 items-baseline gap-3">
                      <span className="ledger-tabular rounded-sm border border-border-subtle bg-bg-subtle px-2 py-0.5 font-mono text-xs font-semibold text-text-primary">
                        {branch.code}
                      </span>
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-text-primary">
                          {branch.name}
                        </p>
                        <p className="text-xs text-text-muted">
                          {branch.location} · Ongkos transfer dasar Rp{' '}
                          <span className="ledger-tabular">
                            {branch.transfer_cost_base_idr.toLocaleString('id-ID')}
                          </span>
                        </p>
                      </div>
                    </div>

                    <div className="flex items-center gap-3">
                      <span className="badge-safe inline-flex items-center rounded-sm border px-2 py-0.5 text-xs font-semibold">
                        {branch.health_status}
                      </span>
                      <Link
                        to={`/inventory?branch_id=${encodeURIComponent(branch.id)}`}
                        className="ledger-focus-ring rounded-sm px-2 py-1 text-xs font-semibold text-emerald-700 underline decoration-emerald-200 underline-offset-4 hover:text-emerald-600"
                      >
                        Lihat stok
                      </Link>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
