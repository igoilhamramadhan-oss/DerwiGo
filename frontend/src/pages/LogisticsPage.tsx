import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';

import { useDemoSession } from '../context/DemoSessionContext';

export function LogisticsPage() {
  const [searchParams] = useSearchParams();
  const { demoStatus, role, selectedBranch, branchesState, branches, retryBranches } =
    useDemoSession();
  const [confirmMessage, setConfirmMessage] = useState<string | null>(null);

  const queryBranchId = searchParams.get('branch');
  const queryMatchedBranch =
    queryBranchId && branches.length > 0
      ? branches.find((branch) => branch.id === queryBranchId) ?? null
      : null;

  const hasInvalidQueryBranch =
    Boolean(queryBranchId) && branchesState.status === 'ready' && branches.length > 0 && !queryMatchedBranch;

  const focusedBranch =
    queryMatchedBranch ?? selectedBranch ?? (branches.length > 0 ? branches[0] : null);

  const handleConfirmPlaceholder = () => {
    if (!focusedBranch) {
      return;
    }
    setConfirmMessage(
      `Sesi demo aktif untuk ${focusedBranch.code}. Daftar tiket transfer IN_TRANSIT dan aksi konfirmasi penerimaan nyata hadir di E2-S4.`,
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
            Logistik Dapur &amp; Penerimaan Transfer
          </h1>
          <p className="mt-1 text-sm text-text-secondary sm:text-base">
            Daftar tiket transfer antar-cabang terkunci batch FEFO dan status pengiriman pemasok.
          </p>
        </div>

        <span
          className={`inline-flex items-center rounded-sm border px-2.5 py-1 text-xs font-semibold ${
            role === 'KITCHEN_HEAD' ? 'badge-transit' : 'border-border-subtle bg-bg-subtle text-text-secondary'
          }`}
        >
          {role === 'KITCHEN_HEAD' ? 'Mode Kepala Dapur' : 'Mode Manajer Operasional'}
        </span>
      </div>

      {hasInvalidQueryBranch && focusedBranch && (
        <div
          role="status"
          className="ledger-panel border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-700"
        >
          Parameter cabang <span className="font-mono">{queryBranchId}</span> tidak ditemukan;
          tampilan dialihkan aman ke cabang pertama ({focusedBranch.code}).
        </div>
      )}

      {branchesState.status === 'loading' && (
        <section className="ledger-card border border-border-subtle bg-bg-card p-6">
          <p className="text-sm text-text-secondary">Memuat daftar cabang…</p>
          <div className="mt-3 h-16 rounded-md bg-bg-inset" />
        </section>
      )}

      {branchesState.status === 'error' && (
        <section
          role="alert"
          className="ledger-panel border border-danger-200 bg-danger-50 p-6 text-sm text-danger-700"
        >
          <p className="font-medium">{branchesState.message}</p>
          <button
            type="button"
            onClick={() => void retryBranches()}
            className="ledger-focus-ring mt-3 inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md border border-danger-600 bg-bg-card px-4 text-xs font-semibold text-danger-700"
          >
            Coba Lagi
          </button>
        </section>
      )}

      {branchesState.status === 'ready' && !focusedBranch && (
        <section className="ledger-card border border-border-subtle bg-bg-card p-6 text-sm text-text-secondary">
          Belum ada data cabang terdaftar. Jalankan seeder baseline untuk mengisi 3 cabang awal.
        </section>
      )}

      {branchesState.status === 'ready' && focusedBranch && (
        <section className="ledger-card border border-border-strong bg-bg-card p-6">
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-border-subtle pb-4">
            <div>
              <span className="badge-transit inline-flex items-center rounded-sm border px-2 py-0.5 text-xs font-semibold">
                IN_TRANSIT READY
              </span>
              <h2
                className="mt-2 text-lg font-bold text-text-primary"
                style={{ fontFamily: 'var(--font-display)' }}
              >
                Fokus Cabang: {focusedBranch.code} — {focusedBranch.name}
              </h2>
              <p className="text-sm text-text-secondary">{focusedBranch.location}</p>
            </div>

            <button
              type="button"
              onClick={handleConfirmPlaceholder}
              disabled={!demoStatus.session_active}
              className="ledger-focus-ring inline-flex min-h-11 cursor-pointer items-center justify-center rounded-md bg-emerald-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:bg-bg-inset disabled:text-text-muted lg:min-h-10"
            >
              Konfirmasi Barang Diterima
            </button>
          </div>

          {confirmMessage && (
            <div className="ledger-panel mt-4 border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
              {confirmMessage}
            </div>
          )}

          <p className="mt-4 text-sm text-text-secondary">
            Belum ada tiket transfer berstatus IN_TRANSIT pada kerangka awal ini. Setelah E2-S2 dan
            E2-S4 terpasang, kepala dapur cabang dapat mengonfirmasi penerimaan barang langsung di
            panel ini.
          </p>
        </section>
      )}
    </div>
  );
}
