import { Link } from 'react-router-dom';
import { formatQty, formatSnapshotTimestamp } from '../../lib/format';
import type { TransferTicketResponse } from '../../types/api';

interface TransferTicketListProps {
  tickets: TransferTicketResponse[];
  isKitchenHead: boolean;
  isSessionActive: boolean;
  confirmingTicketId: string | null;
  onConfirmTicket: (ticketId: string) => void;
}

function getExpiryBadgeClass(badge: TransferTicketResponse['expiry_badge']): string {
  if (badge === 'SAFE') {
    return 'badge-safe';
  }
  return 'badge-expiring';
}

export function TransferTicketList({
  tickets,
  isKitchenHead,
  isSessionActive,
  confirmingTicketId,
  onConfirmTicket,
}: TransferTicketListProps) {
  if (tickets.length === 0) {
    return (
      <div className="ledger-card border border-border-subtle bg-bg-card p-6 text-sm text-text-secondary">
        <p className="font-semibold text-text-primary">Belum ada tiket transfer internal.</p>
        <p className="mt-1">
          Tiket transfer FEFO akan muncul di sini setelah Manajer menyetujui rekomendasi transfer antar-cabang.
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
      {tickets.map((ticket) => {
        const isInTransit = ticket.status === 'IN_TRANSIT';
        const isConfirming = confirmingTicketId === ticket.ticket_id;
        const canConfirm = isSessionActive && isKitchenHead && isInTransit && confirmingTicketId === null;
        const shortTicketId = ticket.ticket_id.slice(0, 8).toUpperCase();

        return (
          <article
            key={ticket.ticket_id}
            className="ledger-card border border-border-subtle bg-bg-card p-4 sm:p-5"
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`inline-flex items-center rounded-sm px-2 py-0.5 text-xs font-bold ${
                      isInTransit ? 'badge-transit' : 'badge-received'
                    }`}
                  >
                    {ticket.status}
                  </span>
                  <span className="font-mono text-xs text-text-muted" title={ticket.ticket_id}>
                    #{shortTicketId}
                  </span>
                  {ticket.expiry_badge && (
                    <span
                      className={`inline-flex items-center rounded-sm px-2 py-0.5 text-xs font-semibold ${getExpiryBadgeClass(
                        ticket.expiry_badge,
                      )}`}
                    >
                      {ticket.expiry_badge}
                      {typeof ticket.hours_to_expiry === 'number'
                        ? ` (${ticket.hours_to_expiry.toFixed(1)} jam)`
                        : ''}
                    </span>
                  )}
                </div>

                <h3 className="text-base font-bold text-text-primary">
                  {ticket.ingredient_name}{' '}
                  <span className="ledger-tabular font-mono text-sm font-semibold text-emerald-700">
                    {formatQty(ticket.qty, ticket.ingredient_unit)}
                  </span>
                </h3>

                <p className="text-sm text-text-secondary">
                  {ticket.source_branch_name} ({ticket.source_branch_id}) -&gt; {ticket.target_branch_name} (
                  {ticket.target_branch_id})
                </p>

                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-text-muted">
                  <span>
                    Batch Donor: <code className="font-mono text-text-primary">{ticket.locked_batch_id}</code>
                  </span>
                  <span>Dibuat: {formatSnapshotTimestamp(ticket.created_at)}</span>
                  {ticket.received_at && (
                    <span>Diterima: {formatSnapshotTimestamp(ticket.received_at)}</span>
                  )}
                </div>
              </div>

              <div className="flex shrink-0 flex-col items-stretch sm:items-end">
                <button
                  type="button"
                  disabled={!canConfirm}
                  onClick={() => onConfirmTicket(ticket.ticket_id)}
                  className="ledger-focus-ring inline-flex min-h-11 cursor-pointer items-center justify-center rounded-md bg-emerald-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:bg-bg-inset disabled:text-text-muted lg:min-h-10"
                >
                  {isConfirming ? 'Sedang mengonfirmasi…' : 'Konfirmasi Barang Diterima'}
                </button>
              </div>
            </div>
          </article>
        );
      })}
    </div>
  );
}
