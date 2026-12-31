import { formatIdr, formatQty, formatSnapshotTimestamp } from '../../lib/format';
import type { PurchaseOrderListItem } from '../../types/api';

interface PurchaseOrdersTableProps {
  orders: PurchaseOrderListItem[];
}

export function PurchaseOrdersTable({ orders }: PurchaseOrdersTableProps) {
  if (orders.length === 0) {
    return (
      <div className="ledger-panel border border-border-subtle bg-bg-subtle p-6 text-center text-sm text-text-secondary">
        Belum ada Purchase Order (PO) pemasok untuk cakupan cabang saat ini.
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
          Daftar Purchase Order (PO) Pemasok
        </h2>
        <p className="mt-0.5 text-sm text-text-secondary">
          Setiap pengiriman PO dilindungi kunci idempotensi UUID untuk mencegah transaksi ganda.
        </p>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[840px] border-collapse text-left text-sm">
          <thead className="bg-bg-subtle text-xs font-semibold text-text-muted">
            <tr>
              <th className="px-5 py-3">Waktu</th>
              <th className="px-4 py-3">Pemasok</th>
              <th className="px-4 py-3">Cabang Tujuan</th>
              <th className="px-4 py-3">Bahan Baku</th>
              <th className="px-4 py-3 text-right">Jumlah</th>
              <th className="px-4 py-3 text-right">Total Biaya</th>
              <th className="px-4 py-3">Idempotency Key</th>
              <th className="px-5 py-3">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border-subtle">
            {orders.map((po) => (
              <tr key={po.po_id} className="hover:bg-bg-subtle/60">
                <td className="ledger-tabular px-5 py-3 text-xs text-text-muted">
                  {formatSnapshotTimestamp(po.created_at)}
                </td>
                <td className="px-4 py-3 font-semibold text-text-primary">{po.supplier_name}</td>
                <td className="px-4 py-3 text-text-secondary">{po.target_branch_name}</td>
                <td className="px-4 py-3 text-text-primary">{po.ingredient_name}</td>
                <td className="ledger-tabular px-4 py-3 text-right font-mono text-text-primary">
                  {formatQty(po.qty, po.ingredient_unit)}
                </td>
                <td className="ledger-tabular px-4 py-3 text-right font-mono font-semibold text-text-primary">
                  {formatIdr(po.total_cost_idr)}
                </td>
                <td className="px-4 py-3 font-mono text-xs text-text-muted">
                  {po.idempotency_key}
                </td>
                <td className="px-5 py-3">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="badge-safe inline-flex items-center rounded-sm border px-2 py-0.5 font-mono text-xs font-semibold">
                      {po.status}
                    </span>
                    {po.duplicate_prevented && (
                      <span className="badge-expiring inline-flex items-center rounded-sm border px-1.5 py-0.5 font-mono text-[11px] font-semibold">
                        DUPLIKAT DICEGAH
                      </span>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
