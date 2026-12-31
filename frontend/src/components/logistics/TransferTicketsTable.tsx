import { formatQty, formatSnapshotTimestamp } from '../../lib/format';
import type { DemoRole, StockHealthBadge, TransferTicketResponse } from '../../types/api';

interface TransferTicketsTableProps {
  tickets: TransferTicketResponse[];
  sessionActive: boolean;
  role: DemoRole;
  activeBranchId: string | null;
  confirmingTicketId: string | null;
  onConfirm: (ticket: TransferTicketResponse) => Promise<void>;
}

const EXPIRY_BADGE_MAP: Record<StockHealthBadge, string> = {
  SAFE: 'badge-safe',
  EXPIRING_SOON: 'badge-expiring',
  CRITICAL: 'badge-override',
};

export function TransferTicketsTable({
  tickets,
  sessionActive,
  role,
  activeBranchId,
  confirmingTicketId,
  onConfirm,
}: TransferTicketsTableProps) {
  if (tickets.length === 0) {
    return (
      <div className="ledger-panel border border-border-subtle bg-bg-subtle p-6 text-center text-sm text-text-secondary">
        Belum ada tiket transfer FEFO untuk cakupan cabang saat ini. Jalankan simulasi What-If di
        layar Komando untuk menerbitkan tiket baru.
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
          Daftar Tiket Transfer FEFO
        </h2>
        <p className="mt-0.5 text-sm text-text-secondary">
          Tiket berstatus <span className="font-mono text-xs">IN_TRANSIT</span> ditampilkan paling
          atas dan mewarisi tanggal kedaluwarsa batch donor.
        </p>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[880px] border-collapse text-left text-sm">
          <thead className="bg-bg-subtle text-xs font-semibold text-text-muted">
            <tr>
              <th className="px-5 py-3">Rute Cabang</th>
              <th className="px-4 py-3">Batch Donor</th>
              <th className="px-4 py-3">Bahan Baku</th>
              <th className="px-4 py-3 text-right">Jumlah</th>
              <th className="px-4 py-3">Kedaluwarsa</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-5 py-3 text-right">Aksi</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border-subtle">
            {tickets.map((ticket) => {
              const isInTransit = ticket.status === 'IN_TRANSIT';
              const isTargetMatch = !activeBranchId || ticket.target_branch_id === activeBranchId;
              const canConfirm = sessionActive && role === 'KITCHEN_HEAD' && isInTransit && isTargetMatch;
              const isConfirming = confirmingTicketId === ticket.ticket_id;
              const expiryClass = ticket.expiry_badge
                ? EXPIRY_BADGE_MAP[ticket.expiry_badge] ?? 'badge-safe'
                : 'badge-safe';

              return (
                <tr key={ticket.ticket_id} className="hover:bg-bg-subtle/60">
                  <td className="px-5 py-3 text-text-primary">
                    <span className="font-medium">{ticket.source_branch_name}</span>
                    <span className="mx-1.5 text-text-muted">→</span>
                    <span className="font-medium">{ticket.target_branch_name}</span>
                  </td>
                  <td className="px-4 py-3 font-mono text-xs font-semibold text-text-primary">
                    {ticket.locked_batch_id}
                  </td>
                  <td className="px-4 py-3 text-text-primary">{ticket.ingredient_name}</td>
                  <td className="ledger-tabular px-4 py-3 text-right font-mono font-semibold text-text-primary">
                    {formatQty(ticket.qty, ticket.ingredient_unit)}
                  </td>
                  <td className="px-4 py-3">
                    <div className="space-y-1">
                      <p className="ledger-tabular text-xs text-text-secondary">
                        {formatSnapshotTimestamp(ticket.expires_at)}
                      </p>
                      {ticket.expiry_badge && (
                        <span
                          className={`${expiryClass} inline-flex items-center rounded-sm border px-1.5 py-0.5 font-mono text-[11px] font-semibold`}
                        >
                          {ticket.expiry_badge}
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`${
                        isInTransit ? 'badge-transit' : 'badge-received'
                      } inline-flex items-center rounded-sm border px-2 py-0.5 font-mono text-xs font-semibold`}
                    >
                      {ticket.status}
                    </span>
                  </td>
                  <td className="px-5 py-3 text-right">
                    {isInTransit ? (
                      <button
                        type="button"
                        onClick={() => void onConfirm(ticket)}
                        disabled={!canConfirm || isConfirming}
                        className="ledger-focus-ring inline-flex min-h-9 cursor-pointer items-center justify-center rounded-md bg-emerald-600 px-3 text-xs font-semibold text-white transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:bg-bg-inset disabled:text-text-muted"
                      >
                        {isConfirming ? 'Memproses…' : 'Konfirmasi Barang Diterima'}
                      </button>
                    ) : (
                      <span className="ledger-tabular text-xs text-text-muted">
                        Diterima {formatSnapshotTimestamp(ticket.received_at)}
                      </span>
                    )}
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
