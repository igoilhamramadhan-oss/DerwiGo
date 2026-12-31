import { formatQty, formatSnapshotTimestamp } from '../../lib/format';
import type { InventoryBatchResponse, StockHealthBadge } from '../../types/api';

interface BatchFefoTableProps {
  batches: InventoryBatchResponse[];
}

const BADGE_CLASS_MAP: Record<StockHealthBadge, string> = {
  SAFE: 'badge-safe',
  EXPIRING_SOON: 'badge-expiring',
  CRITICAL: 'badge-override',
};

export function BatchFefoTable({ batches }: BatchFefoTableProps) {
  if (batches.length === 0) {
    return (
      <div className="ledger-panel border border-border-subtle bg-bg-subtle p-6 text-center text-sm text-text-secondary">
        Tidak ada batch stok untuk filter cabang atau bahan baku yang dipilih.
      </div>
    );
  }

  return (
    <section className="ledger-card overflow-hidden border border-border-subtle bg-bg-card">
      <div className="border-b border-border-subtle px-5 py-4">
        <h2
          className="text-lg font-bold text-text-primary"
          style={{ fontFamily: 'var(--font-display)' }}
        >
          Daftar Batch Stok (Urutan FEFO)
        </h2>
        <p className="mt-0.5 text-sm text-text-secondary">
          Diurutkan langsung oleh server dari tanggal kedaluwarsa paling dekat.
        </p>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[760px] border-collapse text-left text-sm">
          <thead className="bg-bg-subtle text-xs font-semibold uppercase tracking-wide text-text-muted">
            <tr>
              <th className="px-5 py-3">Batch ID</th>
              <th className="px-4 py-3">Cabang</th>
              <th className="px-4 py-3">Bahan Baku</th>
              <th className="px-4 py-3 text-right">Sisa Stok</th>
              <th className="px-4 py-3">Kedaluwarsa</th>
              <th className="px-4 py-3 text-right">Sisa Jam</th>
              <th className="px-5 py-3">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border-subtle">
            {batches.map((batch) => {
              const badgeClass = BADGE_CLASS_MAP[batch.status_badge] ?? BADGE_CLASS_MAP.SAFE;
              return (
                <tr key={batch.batch_id} className="hover:bg-bg-subtle/60">
                  <td className="px-5 py-3 font-mono text-xs font-semibold text-text-primary">
                    {batch.batch_id}
                  </td>
                  <td className="px-4 py-3 text-text-secondary">{batch.branch_name}</td>
                  <td className="px-4 py-3 font-medium text-text-primary">
                    {batch.ingredient_name}
                  </td>
                  <td className="ledger-tabular px-4 py-3 text-right font-mono font-semibold text-text-primary">
                    {formatQty(batch.remaining_qty, batch.unit)}
                  </td>
                  <td className="ledger-tabular px-4 py-3 text-text-secondary">
                    {formatSnapshotTimestamp(batch.expires_at)}
                  </td>
                  <td className="ledger-tabular px-4 py-3 text-right font-mono text-text-primary">
                    {batch.hours_to_expiry.toFixed(1)} jam
                  </td>
                  <td className="px-5 py-3">
                    <span
                      className={`${badgeClass} inline-flex items-center rounded-sm border px-2 py-0.5 font-mono text-xs font-semibold`}
                    >
                      {batch.status_badge}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
