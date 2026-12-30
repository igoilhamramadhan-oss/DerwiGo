import { Link } from 'react-router-dom';

import type { BranchSummary, StockHealthBadge } from '../../types/api';

interface BranchHealthGridProps {
  status: 'loading' | 'ready' | 'error';
  branches: BranchSummary[];
  errorMessage?: string;
  onRetry: () => void;
}

const BRANCH_BADGE_MAP: Record<StockHealthBadge, { badgeClass: string; label: string }> = {
  SAFE: { badgeClass: 'badge-safe', label: 'SAFE' },
  EXPIRING_SOON: { badgeClass: 'badge-expiring', label: 'EXPIRING_SOON' },
  CRITICAL: { badgeClass: 'badge-override', label: 'CRITICAL' },
};

function formatRupiah(amount: number): string {
  return `Rp ${amount.toLocaleString('id-ID')}`;
}

export function BranchHealthGrid({
  status,
  branches,
  errorMessage,
  onRetry,
}: BranchHealthGridProps) {
  if (status === 'loading') {
    return (
      <section aria-label="Kesehatan stok cabang" aria-busy="true" className="space-y-3">
        <p className="text-sm text-text-secondary">
          Memuat daftar cabang dan status stok...
        </p>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((slot) => (
            <div
              key={slot}
              className="ledger-card h-44 border border-border-subtle bg-bg-card p-4"
            >
              <div className="h-4 w-20 rounded-sm bg-bg-inset" />
              <div className="mt-3 h-5 w-44 rounded-sm bg-bg-inset" />
              <div className="mt-6 h-10 w-full rounded-sm bg-bg-inset" />
            </div>
          ))}
        </div>
      </section>
    );
  }

  if (status === 'error') {
    return (
      <section aria-label="Kesehatan stok cabang">
        <div
          role="alert"
          className="ledger-panel border border-danger-200 bg-danger-50 p-4 text-sm text-danger-700"
        >
          <p className="font-medium">
            {errorMessage ?? 'Daftar cabang gagal dimuat dari server.'}
          </p>
          <button
            type="button"
            onClick={onRetry}
            className="ledger-focus-ring mt-3 inline-flex min-h-11 items-center justify-center rounded-md border border-danger-600 bg-bg-card px-4 text-xs font-semibold text-danger-700 transition-colors hover:bg-danger-50 sm:min-h-10"
          >
            Coba Lagi
          </button>
        </div>
      </section>
    );
  }

  if (branches.length === 0) {
    return (
      <section aria-label="Kesehatan stok cabang">
        <div className="ledger-panel border border-border-subtle bg-bg-subtle p-4 text-sm text-text-secondary">
          Belum ada data cabang terdaftar. Jalankan seeder baseline untuk mengisi 3 cabang awal.
        </div>
      </section>
    );
  }

  return (
    <section aria-label="Kesehatan stok cabang">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {branches.map((branch) => {
          const badge = BRANCH_BADGE_MAP[branch.health_status] ?? BRANCH_BADGE_MAP.SAFE;
          return (
            <article
              key={branch.id}
              className="ledger-card flex flex-col justify-between gap-3 border border-border-subtle bg-bg-card p-4"
            >
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-semibold text-text-muted">
                    {branch.code}
                  </span>
                  <span
                    className={`${badge.badgeClass} inline-flex shrink-0 items-center rounded-sm border px-2 py-0.5 font-mono text-xs font-semibold`}
                  >
                    {badge.label}
                  </span>
                </div>

                <div className="min-w-0">
                  <h2
                    className="truncate text-base font-bold text-text-primary"
                    style={{ fontFamily: 'var(--font-display)' }}
                  >
                    {branch.name}
                  </h2>
                  <p className="truncate text-xs text-text-secondary">{branch.location}</p>
                </div>
              </div>

              <div className="border-t border-border-subtle pt-3">
                <dl className="grid grid-cols-3 gap-2">
                  <div className="min-w-0">
                    <dt className="text-xs text-text-muted">Bahan Kritis</dt>
                    <dd
                      className={`ledger-tabular mt-0.5 font-mono text-sm font-bold ${
                        branch.critical_ingredient_count > 0
                          ? 'text-danger-700'
                          : 'text-text-primary'
                      }`}
                    >
                      {branch.critical_ingredient_count}
                    </dd>
                  </div>
                  <div className="min-w-0">
                    <dt className="text-xs text-text-muted">Hampir Exp</dt>
                    <dd
                      className={`ledger-tabular mt-0.5 font-mono text-sm font-bold ${
                        branch.expiring_batch_count > 0
                          ? 'text-terracotta-700'
                          : 'text-text-primary'
                      }`}
                    >
                      {branch.expiring_batch_count}
                    </dd>
                  </div>
                  <div className="min-w-0">
                    <dt className="text-xs text-text-muted">Ongkos Transfer</dt>
                    <dd className="ledger-tabular mt-0.5 truncate font-mono text-xs font-semibold text-text-primary">
                      {formatRupiah(branch.transfer_cost_base_idr)}
                    </dd>
                  </div>
                </dl>

                <div className="mt-3 flex justify-end">
                  <Link
                    to={`/inventory?branch_id=${encodeURIComponent(branch.id)}`}
                    className="ledger-focus-ring inline-flex min-h-11 items-center rounded-sm px-2 text-xs font-semibold text-emerald-700 underline decoration-emerald-200 underline-offset-4 transition-colors hover:text-emerald-600 sm:min-h-8"
                  >
                    Lihat stok →
                  </Link>
                </div>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
