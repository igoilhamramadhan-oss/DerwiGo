import { formatIdr, formatQty } from '../../lib/format';
import type { SupplierCatalogItem, SupplierTier } from '../../types/api';

interface SupplierCatalogTableProps {
  catalog: SupplierCatalogItem[];
}

const TIER_BADGE_MAP: Record<SupplierTier, string> = {
  PRIMARY: 'badge-safe',
  BACKUP: 'badge-expiring',
  EMERGENCY: 'badge-transit',
};

export function SupplierCatalogTable({ catalog }: SupplierCatalogTableProps) {
  if (catalog.length === 0) {
    return (
      <div className="ledger-panel border border-border-subtle bg-bg-subtle p-6 text-center text-sm text-text-secondary">
        Belum ada data katalog pemasok untuk bahan baku yang dipilih.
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
          Katalog Pemasok Simulasi (Mock API)
        </h2>
        <p className="mt-0.5 text-sm text-text-secondary">
          Perbandingan harga efektif, MOQ, dan waktu kirim (lead time) antar pemasok.
        </p>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[760px] border-collapse text-left text-sm">
          <thead className="bg-bg-subtle text-xs font-semibold uppercase tracking-wide text-text-muted">
            <tr>
              <th className="px-5 py-3">Pemasok</th>
              <th className="px-4 py-3">Tier</th>
              <th className="px-4 py-3">Bahan Target</th>
              <th className="px-4 py-3 text-right">Harga Efektif</th>
              <th className="px-4 py-3 text-right">MOQ</th>
              <th className="px-4 py-3 text-right">Lead Time</th>
              <th className="px-5 py-3">Sumber</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border-subtle">
            {catalog.map((item) => {
              const effectivePrice = item.effective_unit_price_idr ?? item.unit_price_idr;
              const tierClass = TIER_BADGE_MAP[item.tier] ?? TIER_BADGE_MAP.PRIMARY;
              return (
                <tr key={item.id} className="hover:bg-bg-subtle/60">
                  <td className="px-5 py-3 font-semibold text-text-primary">{item.name}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`${tierClass} inline-flex items-center rounded-sm border px-2 py-0.5 font-mono text-xs font-semibold`}
                    >
                      {item.tier}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-text-secondary">
                    {item.target_ingredient_name ?? 'Semua Bahan'}
                  </td>
                  <td className="ledger-tabular px-4 py-3 text-right font-mono font-semibold text-text-primary">
                    {formatIdr(effectivePrice)}
                  </td>
                  <td className="ledger-tabular px-4 py-3 text-right font-mono text-text-primary">
                    {formatQty(item.moq_qty)}
                  </td>
                  <td className="ledger-tabular px-4 py-3 text-right font-mono text-text-secondary">
                    {item.lead_time_hours} jam
                  </td>
                  <td className="px-5 py-3">
                    <span className="inline-flex items-center rounded-sm border border-border-subtle bg-bg-subtle px-2 py-0.5 font-mono text-xs font-semibold text-text-secondary">
                      {item.is_mock_api ? 'MOCK_API' : 'MANUAL'}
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
