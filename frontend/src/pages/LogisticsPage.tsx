import { useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';

import { PurchaseOrdersTable } from '../components/logistics/PurchaseOrdersTable';
import { TransferTicketsTable } from '../components/logistics/TransferTicketsTable';
import { useDemoSession } from '../context/DemoSessionContext';
import {
  confirmTransferTicket,
  fetchPurchaseOrders,
  fetchTransferTickets,
} from '../lib/api';
import type { PurchaseOrderListItem, TransferTicketResponse } from '../types/api';

type LogisticsTab = 'transfers' | 'purchase-orders';

export function LogisticsPage() {
  const [searchParams] = useSearchParams();
  const { demoStatus, sessionToken, role, selectedBranch, branches, branchesState, retryBranches } =
    useDemoSession();

  const [activeTab, setActiveTab] = useState<LogisticsTab>('transfers');
  const [loading, setLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [confirmSuccess, setConfirmSuccess] = useState<string | null>(null);
  const [confirmingTicketId, setConfirmingTicketId] = useState<string | null>(null);
  const [transfers, setTransfers] = useState<TransferTicketResponse[]>([]);
  const [orders, setOrders] = useState<PurchaseOrderListItem[]>([]);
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

  const activeBranchId =
    role === 'KITCHEN_HEAD'
      ? selectedBranch?.id ?? queryMatchedBranch?.id ?? null
      : queryMatchedBranch?.id ?? null;

  const loadLogisticsData = useCallback(async () => {
    const reqId = ++requestSeqRef.current;
    setLoading(true);
    setErrorMessage(null);

    const [transfersRes, ordersRes] = await Promise.all([
      fetchTransferTickets({ targetBranchId: activeBranchId }),
      fetchPurchaseOrders(activeBranchId),
    ]);

    if (!isMountedRef.current || reqId !== requestSeqRef.current) {
      return;
    }

    if (!transfersRes.ok) {
      setErrorMessage(transfersRes.message);
      setLoading(false);
      return;
    }
    if (!ordersRes.ok) {
      setErrorMessage(ordersRes.message);
      setLoading(false);
      return;
    }

    setTransfers(transfersRes.data);
    setOrders(ordersRes.data);
    setLoading(false);
  }, [activeBranchId]);

  useEffect(() => {
    void loadLogisticsData();
  }, [loadLogisticsData]);

  const handleConfirmTransfer = async (ticket: TransferTicketResponse) => {
    setConfirmError(null);
    setConfirmSuccess(null);
    setConfirmingTicketId(ticket.ticket_id);

    const result = await confirmTransferTicket(
      ticket.ticket_id,
      { branch_id: activeBranchId ?? ticket.target_branch_id },
      sessionToken,
    );
    setConfirmingTicketId(null);

    if (!result.ok) {
      if (result.status === 401) {
        setConfirmError(
          'Sesi demo belum aktif atau sudah kedaluwarsa. Klik "Aktifkan Sesi Demo (1-Klik)" di bilah atas lalu coba lagi.',
        );
      } else {
        setConfirmError(result.message);
      }
      return;
    }

    setConfirmSuccess(
      `Barang diterima! Batch FEFO baru berhasil dibuat: ${result.data.created_batch.batch_id}.`,
    );
    await Promise.all([loadLogisticsData(), retryBranches()]);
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
            Daftar tiket transfer antar-cabang terkunci batch FEFO dan status pengiriman PO pemasok.
          </p>
        </div>

        <span
          className={`inline-flex items-center rounded-sm border px-2.5 py-1 text-xs font-semibold ${
            role === 'KITCHEN_HEAD'
              ? 'badge-transit'
              : 'border-border-subtle bg-bg-subtle text-text-secondary'
          }`}
        >
          {role === 'KITCHEN_HEAD'
            ? `Mode Kepala Dapur${activeBranchId ? ` (${activeBranchId})` : ''}`
            : 'Mode Manajer Operasional'}
        </span>
      </div>

      {(role !== 'KITCHEN_HEAD' || !demoStatus.session_active) && (
        <div className="ledger-panel border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-700">
          Untuk mengonfirmasi penerimaan barang, aktifkan Sesi Demo (1-Klik) dan ubah Role
          Switcher ke Kepala Dapur Cabang tujuan.
        </div>
      )}

      {hasInvalidQueryBranch && focusedBranch && (
        <div
          role="status"
          className="ledger-panel border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-700"
        >
          Parameter cabang <span className="font-mono">{queryBranchId}</span> tidak ditemukan;
          tampilan dialihkan aman ke cabang pertama ({focusedBranch.code}).
        </div>
      )}

      {focusedBranch && (
        <p className="text-sm font-medium text-text-secondary">
          Fokus Cabang: {focusedBranch.code} — {focusedBranch.name}
        </p>
      )}

      {confirmError && (
        <div
          role="alert"
          className="ledger-panel border border-danger-200 bg-danger-50 px-4 py-3 text-sm text-danger-700"
        >
          {confirmError}
        </div>
      )}

      {confirmSuccess && (
        <div className="ledger-panel border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-700">
          {confirmSuccess}
        </div>
      )}

      <div role="tablist" aria-label="Menu Logistik" className="flex flex-wrap gap-2">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'transfers'}
          onClick={() => setActiveTab('transfers')}
          className={`ledger-focus-ring inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md border px-4 text-sm font-semibold transition-colors ${
            activeTab === 'transfers'
              ? 'border-emerald-600 bg-emerald-600 text-white'
              : 'border-border-subtle bg-bg-card text-text-secondary hover:bg-bg-subtle hover:text-text-primary'
          }`}
        >
          Tiket Transfer FEFO
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'purchase-orders'}
          onClick={() => setActiveTab('purchase-orders')}
          className={`ledger-focus-ring inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md border px-4 text-sm font-semibold transition-colors ${
            activeTab === 'purchase-orders'
              ? 'border-emerald-600 bg-emerald-600 text-white'
              : 'border-border-subtle bg-bg-card text-text-secondary hover:bg-bg-subtle hover:text-text-primary'
          }`}
        >
          Daftar PO Pemasok
        </button>
      </div>

      {loading && (
        <div
          className="ledger-card space-y-3 border border-border-subtle bg-bg-card p-6"
          aria-busy="true"
        >
          <p className="text-sm text-text-secondary">Memuat data logistik…</p>
          <div className="h-10 rounded-md bg-bg-inset" />
          <div className="h-10 rounded-md bg-bg-inset" />
        </div>
      )}

      {!loading && errorMessage && (
        <div
          role="alert"
          className="ledger-panel border border-danger-200 bg-danger-50 p-4 text-sm text-danger-700"
        >
          <p className="font-medium">{errorMessage}</p>
          <button
            type="button"
            onClick={() => void loadLogisticsData()}
            className="ledger-focus-ring mt-3 inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md border border-danger-600 bg-bg-card px-4 text-xs font-semibold text-danger-700"
          >
            Coba Lagi
          </button>
        </div>
      )}

      {!loading && !errorMessage && activeTab === 'transfers' && (
        <TransferTicketsTable
          tickets={transfers}
          sessionActive={demoStatus.session_active}
          role={role}
          activeBranchId={activeBranchId}
          confirmingTicketId={confirmingTicketId}
          onConfirm={handleConfirmTransfer}
        />
      )}

      {!loading && !errorMessage && activeTab === 'purchase-orders' && (
        <PurchaseOrdersTable orders={orders} />
      )}
    </div>
  );
}
