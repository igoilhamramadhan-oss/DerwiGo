import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';

import { PurchaseOrderList } from '../components/logistics/PurchaseOrderList';
import { TransferTicketList } from '../components/logistics/TransferTicketList';
import { useDemoSession } from '../context/DemoSessionContext';
import {
  confirmLogisticsTransfer,
  fetchLogisticsPurchaseOrders,
  fetchLogisticsTransfers,
} from '../lib/api';
import { formatQty } from '../lib/format';
import type {
  PurchaseOrderListItem,
  TransferConfirmResponse,
  TransferTicketResponse,
} from '../types/api';

function formatAuthAwareError(status: number | undefined, message: string): string {
  if (status === 401) {
    return 'Sesi demo belum aktif atau sudah kedaluwarsa. Klik "Aktifkan Sesi Demo (1-Klik)" di bilah atas lalu coba lagi.';
  }
  return message;
}

export function LogisticsPage() {
  const [searchParams] = useSearchParams();
  const {
    demoStatus,
    sessionToken,
    role,
    selectedBranch,
    branchesState,
    branches,
    retryBranches,
  } = useDemoSession();

  const [tickets, setTickets] = useState<TransferTicketResponse[]>([]);
  const [purchaseOrders, setPurchaseOrders] = useState<PurchaseOrderListItem[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [confirmingTicketId, setConfirmingTicketId] = useState<string | null>(null);
  const [confirmSuccess, setConfirmSuccess] = useState<TransferConfirmResponse | null>(null);

  const requestSeqRef = useRef(0);
  const isMountedRef = useRef(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  const queryBranchId = searchParams.get('branch');
  const queryMatchedBranch =
    queryBranchId && branches.length > 0
      ? branches.find((branch) => branch.id === queryBranchId) ?? null
      : null;

  const hasInvalidQueryBranch =
    Boolean(queryBranchId) &&
    branchesState.status === 'ready' &&
    branches.length > 0 &&
    !queryMatchedBranch;

  const focusedBranch =
    queryMatchedBranch ?? selectedBranch ?? (branches.length > 0 ? branches[0] : null);

  const targetBranchFilter = role === 'KITCHEN_HEAD' ? focusedBranch?.id ?? null : null;

  const loadLogisticsData = useCallback(
    async (options?: { silent?: boolean }) => {
      const silent = options?.silent ?? false;
      const reqId = ++requestSeqRef.current;

      if (!silent) {
        setIsLoading(true);
        setLoadError(null);
      }

      const [transfersRes, posRes] = await Promise.all([
        fetchLogisticsTransfers({ targetBranchId: targetBranchFilter }),
        fetchLogisticsPurchaseOrders(targetBranchFilter),
      ]);

      if (!isMountedRef.current || reqId !== requestSeqRef.current) {
        return;
      }

      if (!transfersRes.ok) {
        setLoadError(transfersRes.message);
        setIsLoading(false);
        return;
      }

      if (!posRes.ok) {
        setLoadError(posRes.message);
        setIsLoading(false);
        return;
      }

      setTickets(transfersRes.data);
      setPurchaseOrders(posRes.data);
      setLoadError(null);
      setIsLoading(false);
    },
    [targetBranchFilter],
  );

  useEffect(() => {
    if (role === 'KITCHEN_HEAD') {
      if (branchesState.status !== 'ready' || !focusedBranch) {
        return;
      }
    }
    void loadLogisticsData();
  }, [role, branchesState.status, focusedBranch, loadLogisticsData]);

  const handleConfirmTicket = async (ticketId: string) => {
    setActionError(null);
    setConfirmSuccess(null);
    setConfirmingTicketId(ticketId);

    const res = await confirmLogisticsTransfer(
      ticketId,
      focusedBranch?.id ?? null,
      sessionToken,
    );

    if (!isMountedRef.current) {
      return;
    }

    setConfirmingTicketId(null);

    if (!res.ok) {
      setActionError(formatAuthAwareError(res.status, res.message));
      if (res.status === 409) {
        void loadLogisticsData({ silent: true });
      }
      return;
    }

    setConfirmSuccess(res.data);
    void loadLogisticsData({ silent: true });
    void retryBranches();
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

        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`inline-flex items-center rounded-sm border px-2.5 py-1 text-xs font-semibold ${
              role === 'KITCHEN_HEAD'
                ? 'badge-transit'
                : 'border-border-subtle bg-bg-subtle text-text-secondary'
            }`}
          >
            {role === 'KITCHEN_HEAD' ? 'Mode Kepala Dapur' : 'Mode Manajer Operasional'}
          </span>

          <button
            type="button"
            disabled={isLoading}
            onClick={() => void loadLogisticsData()}
            className="ledger-focus-ring inline-flex min-h-11 cursor-pointer items-center justify-center rounded-md border border-border-strong bg-bg-card px-4 text-sm font-semibold text-text-primary transition-colors hover:bg-bg-subtle disabled:cursor-not-allowed disabled:bg-bg-inset disabled:text-text-muted lg:min-h-10"
          >
            Segarkan Logistik
          </button>
        </div>
      </div>

      {hasInvalidQueryBranch && focusedBranch && (
        <div
          role="status"
          className="ledger-panel border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-700"
        >
          Cabang dengan parameter <code className="font-mono font-semibold">{queryBranchId}</code>{' '}
          tidak ditemukan. Menampilkan fokus cabang {focusedBranch.code}.
        </div>
      )}

      {focusedBranch && (
        <div className="ledger-panel flex flex-wrap items-center justify-between gap-2 border border-border-subtle bg-bg-card px-4 py-3 text-sm">
          <div>
            <span className="font-semibold text-text-primary">
              Fokus Cabang: {focusedBranch.code}
            </span>
            <span className="text-text-secondary"> ({focusedBranch.name})</span>
          </div>
          {role !== 'KITCHEN_HEAD' && (
            <span className="text-xs text-text-muted">
              Pindah ke peran Kepala Dapur di bilah atas untuk mengonfirmasi penerimaan barang.
            </span>
          )}
        </div>
      )}

      {confirmSuccess && (
        <div
          role="status"
          className="ledger-panel border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800"
        >
          <p className="font-semibold">{confirmSuccess.message}</p>
          <p className="mt-1">
            Batch baru tercatat:{' '}
            <code className="font-mono font-bold">{confirmSuccess.created_batch.batch_id}</code> (
            {formatQty(
              confirmSuccess.created_batch.qty,
              confirmSuccess.ticket.ingredient_unit,
            )}
            ).
          </p>
          <div className="mt-3 flex flex-wrap gap-3">
            <Link
              to="/inventory"
              className="ledger-focus-ring inline-flex min-h-11 items-center rounded-md bg-emerald-600 px-3 text-xs font-semibold text-white hover:bg-emerald-700 lg:min-h-10"
            >
              Buka Stok Cabang
            </Link>
            <Link
              to="/audit-logs"
              className="ledger-focus-ring inline-flex min-h-11 items-center rounded-md border border-emerald-600 bg-bg-card px-3 text-xs font-semibold text-emerald-700 hover:bg-emerald-50 lg:min-h-10"
            >
              Periksa Jejak Audit
            </Link>
          </div>
        </div>
      )}

      {actionError && (
        <div
          role="alert"
          className="ledger-panel border border-danger-200 bg-danger-50 px-4 py-3 text-sm text-danger-700"
        >
          {actionError}
        </div>
      )}

      {loadError ? (
        <div
          role="alert"
          className="ledger-panel flex flex-wrap items-center justify-between gap-3 border border-danger-200 bg-danger-50 p-4 text-sm text-danger-700"
        >
          <span>{loadError}</span>
          <button
            type="button"
            disabled={isLoading}
            onClick={() => void loadLogisticsData()}
            className="ledger-focus-ring inline-flex min-h-11 cursor-pointer items-center justify-center rounded-md border border-danger-700 bg-bg-card px-4 text-sm font-semibold text-danger-700 hover:bg-danger-50 disabled:cursor-not-allowed disabled:opacity-60 lg:min-h-10"
          >
            Coba Lagi
          </button>
        </div>
      ) : isLoading ? (
        <div className="space-y-3" aria-busy="true" aria-label="Memuat data logistik">
          <div className="h-28 animate-pulse rounded-md bg-bg-inset" />
          <div className="h-28 animate-pulse rounded-md bg-bg-inset" />
        </div>
      ) : (
        <div className="space-y-8">
          <section className="space-y-3">
            <h2
              className="text-lg font-bold text-text-primary"
              style={{ fontFamily: 'var(--font-display)' }}
            >
              Tiket Transfer Internal FEFO
            </h2>
            <TransferTicketList
              tickets={tickets}
              isKitchenHead={role === 'KITCHEN_HEAD'}
              isSessionActive={demoStatus.session_active}
              confirmingTicketId={confirmingTicketId}
              onConfirmTicket={(ticketId) => void handleConfirmTicket(ticketId)}
            />
          </section>

          <section className="space-y-3">
            <h2
              className="text-lg font-bold text-text-primary"
              style={{ fontFamily: 'var(--font-display)' }}
            >
              Purchase Order (PO) Pemasok
            </h2>
            <PurchaseOrderList purchaseOrders={purchaseOrders} />
          </section>
        </div>
      )}
    </div>
  );
}
