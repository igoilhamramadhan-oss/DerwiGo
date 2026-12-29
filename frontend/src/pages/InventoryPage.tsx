import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';

import { useDemoSession } from '../context/DemoSessionContext';

export function InventoryPage() {
  const [searchParams] = useSearchParams();
  const { demoStatus, branchesState, branches, retryBranches } = useDemoSession();
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const requestedBranchId = searchParams.get('branch_id');
  const matchedBranch =
    requestedBranchId && branches.length > 0
      ? branches.find((branch) => branch.id === requestedBranchId) ?? null
      : null;

  const handlePlaceholderAction = () => {
    setActionMessage(
      'Sesi demo aktif terverifikasi. Form tambah/ubah Master Data dan tabel batch FEFO akan aktif di E2-S3 dan E2-S5.',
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
            Inventaris Batch &amp; Katalog Pemasok
          </h1>
          <p className="mt-1 text-sm text-text-secondary sm:text-base">
            Daftar stok segar per batch kedaluwarsa, riwayat penjualan POS, serta master data
            cabang, bahan baku, dan pemasok.
          </p>
        </div>

        <button
          type="button"
          onClick={handlePlaceholderAction}
          disabled={!demoStatus.session_active}
          className="ledger-focus-ring inline-flex min-h-11 cursor-pointer items-center justify-center rounded-md bg-emerald-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:bg-bg-inset disabled:text-text-muted lg:min-h-10"
        >
          Tambah Data Master
        </button>
      </div>

      {actionMessage && (
        <div className="ledger-panel border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          {actionMessage}
        </div>
      )}

      {requestedBranchId && !matchedBranch && branchesState.status === 'ready' && branches.length > 0 && (
        <div className="ledger-panel border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-700">
          Filter cabang <span className="font-mono">{requestedBranchId}</span> tidak ditemukan;
          menampilkan ringkasan seluruh cabang.
        </div>
      )}

      <section className="ledger-card border border-border-subtle bg-bg-card p-6">
        <h2
          className="text-lg font-bold text-text-primary"
          style={{ fontFamily: 'var(--font-display)' }}
        >
          {matchedBranch
            ? `Cakupan Cabang: ${matchedBranch.code} — ${matchedBranch.name}`
            : 'Cakupan Seluruh Cabang'}
        </h2>
        <p className="mt-1 text-sm text-text-secondary">
          Tabel batch FEFO, input POS manual, dan katalog 3 pemasok akan ditampilkan di ruang kerja
          ini pada fase berikutnya.
        </p>

        {branchesState.status === 'loading' && (
          <div className="mt-4 space-y-2">
            <p className="text-sm text-text-secondary">Memuat daftar cabang…</p>
            <div className="h-10 rounded-md bg-bg-inset" />
          </div>
        )}

        {branchesState.status === 'error' && (
          <div
            role="alert"
            className="ledger-panel mt-4 border border-danger-200 bg-danger-50 p-4 text-sm text-danger-700"
          >
            <p>{branchesState.message}</p>
            <button
              type="button"
              onClick={() => void retryBranches()}
              className="ledger-focus-ring mt-3 inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md border border-danger-600 bg-bg-card px-4 text-xs font-semibold text-danger-700"
            >
              Coba Lagi
            </button>
          </div>
        )}

        {branchesState.status === 'ready' && branches.length === 0 && (
          <div className="ledger-panel mt-4 border border-border-subtle bg-bg-subtle p-4 text-sm text-text-secondary">
            Belum ada data cabang terdaftar. Jalankan seeder baseline untuk mengisi 3 cabang awal.
          </div>
        )}

        {branchesState.status === 'ready' && branches.length > 0 && (
          <ul className="mt-4 divide-y divide-border-subtle border-t border-border-subtle">
            {(matchedBranch ? [matchedBranch] : branches).map((branch) => (
              <li key={branch.id} className="flex items-center justify-between py-3 text-sm">
                <span className="font-medium text-text-primary">
                  <span className="mr-2 font-mono text-xs text-text-muted">{branch.code}</span>
                  {branch.name}
                </span>
                <span className="badge-safe inline-flex items-center rounded-sm border px-2 py-0.5 text-xs font-semibold">
                  {branch.health_status}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
