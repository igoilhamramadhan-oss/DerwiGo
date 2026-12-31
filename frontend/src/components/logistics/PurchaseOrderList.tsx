import { Link } from 'react-router-dom';
import { formatIdr, formatQty, formatSnapshotTimestamp } from '../../lib/format';
import type { PurchaseOrderListItem } from '../../types/api';

interface PurchaseOrderListProps {
  purchaseOrders: PurchaseOrderListItem[];
}

export function PurchaseOrderList({ purchaseOrders }: PurchaseOrderListProps) {
  if (purchaseOrders.length === 0) {
    return (
      <div className="ledger-card border border-border-subtle bg-bg-card p-6 text-sm text-text-secondary">
        <p className="font-semibold text-text-primary">Belum ada Purchase Order (PO) pemasok.</p>
        <p className="mt-1">
          PO pengadaan akan tercatat di sini setelah disetujui pada antrean keputusan HITL.
        </p>
        <Link
          to="/"
          className="ledger-focus-ring mt-3 inline-flex min-h-11 items-center rounded-md border border-border-strong bg-bg-subtle px-3 text-sm font-semibold text-text-primary hover:bg-bg-inset lg:min-h-10"
        >
          Buka Layar Komando
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {purchaseOrders.map((po) => {
        const shortPoId = po.po_id.slice(0, 8).toUpperCase();
        const shortIdempotency = po.idempotency_key.slice(0, 8);

        return (
          <article key={po.po_id} className="ledger-card border border-border-subtle bg-bg-card p-4 sm:p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="badge-safe inline-flex items-center rounded-sm px-2 py-0.5 text-xs font-bold">
                    {po.status}
                  </span>
                  <span className="font-mono text-xs text-text-muted" title={po.po_id}>
                    PO #{shortPoId}
                  </span>
                  {po.duplicate_prevented && (
                    <span className="badge-override inline-flex items-center rounded-sm px-2 py-0.5 text-xs font-semibold">
                      DUPLIKAT DICEGAH
                    </span>
                  )}
                </div>

                <h3 className="text-base font-bold text-text-primary">
                  {po.ingredient_name}{' '}
                  <span className="ledger-tabular font-mono text-sm font-semibold text-emerald-700">
                    {formatQty(po.qty, po.ingredient_unit)}
                  </span>
                </h3>

                <p className="text-sm text-text-secondary">
                  Pemasok: <span className="font-medium text-text-primary">{po.supplier_name}</span> | Tujuan:{' '}
                  {po.target_branch_name} ({po.target_branch_id})
                </p>

                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-text-muted">
                  <span>
                    Idempotency Key:{' '}
                    <code className="font-mono text-text-primary" title={po.idempotency_key}>
                      {shortIdempotency}…
                    </code>
                  </span>
                  <span>Dibuat: {formatSnapshotTimestamp(po.created_at)}</span>
                </div>
              </div>

              <div className="shrink-0 text-left sm:text-right">
                <p className="text-xs font-medium text-text-muted">Total Biaya</p>
                <p className="ledger-tabular font-mono text-base font-bold text-text-primary">
                  {formatIdr(po.total_cost_idr)}
                </p>
              </div>
            </div>
          </article>
        );
      })}
    </div>
  );
}
