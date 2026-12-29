import type { BranchSummary } from '../types/api';
import StatusBadge from './StatusBadge';

export interface BranchHealthCardsProps {
  branches: BranchSummary[];
  isLoading: boolean;
  errorMessage: string | null;
  onRetry: () => void;
}

export default function BranchHealthCards({
  branches,
  isLoading,
  errorMessage,
  onRetry,
}: BranchHealthCardsProps) {
  if (isLoading) {
    return (
      <section aria-label="Kesehatan Stok Cabang" className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {[0, 1, 2].map((index) => (
          <div
            key={index}
            aria-hidden="true"
            className="ledger-card h-32 animate-pulse border border-border-subtle bg-bg-inset p-5"
          />
        ))}
      </section>
    );
  }

  if (errorMessage) {
    return (
      <section
        aria-label="Kesehatan Stok Cabang"
        className="ledger-card border border-danger-200 bg-danger-50 p-5 text-sm text-danger-700"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="font-medium">{errorMessage}</p>
          <button
            type="button"
            onClick={onRetry}
            className="ledger-btn ledger-focus-ring cursor-pointer border border-danger-200 bg-bg-card px-4 text-sm font-semibold text-danger-700 transition-colors hover:bg-danger-100"
          >
            Coba Lagi
          </button>
        </div>
      </section>
    );
  }

  if (branches.length === 0) {
    return (
      <section
        aria-label="Kesehatan Stok Cabang"
        className="ledger-card border border-border-subtle bg-bg-card p-6 text-sm text-text-secondary"
      >
        Belum ada data cabang yang tersedia untuk dipantau saat ini.
      </section>
    );
  }

  return (
    <section
      aria-label="Kesehatan Stok Cabang"
      className="grid grid-cols-1 gap-4 lg:grid-cols-3"
    >
      {branches.map((branch) => (
        <article
          key={branch.id}
          className="ledger-card border border-border-subtle bg-bg-card p-5 transition-colors hover:border-border-strong"
        >
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <p className="font-mono text-xs font-medium text-text-muted">{branch.code}</p>
              <h2
                className="mt-0.5 truncate text-lg font-bold text-text-primary"
                style={{ fontFamily: 'var(--font-display)' }}
              >
                {branch.name}
              </h2>
              <p className="text-xs text-text-secondary">{branch.location}</p>
            </div>
            <StatusBadge status={branch.health_status} />
          </div>

          <dl className="ledger-tabular mt-4 grid grid-cols-2 gap-3 border-t border-border-subtle pt-3 text-xs">
            <div>
              <dt className="text-text-muted">Batch hampir kedaluwarsa</dt>
              <dd className="mt-0.5 text-base font-bold text-text-primary">
                {branch.expiring_batch_count}
              </dd>
            </div>
            <div>
              <dt className="text-text-muted">Bahan kritis</dt>
              <dd className="mt-0.5 text-base font-bold text-text-primary">
                {branch.critical_ingredient_count ?? 0}
              </dd>
            </div>
          </dl>
        </article>
      ))}
    </section>
  );
}
