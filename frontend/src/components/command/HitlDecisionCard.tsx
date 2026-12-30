import type {
  HitlApproveResponse,
  HitlDraftResponse,
  HitlStatus,
} from '../../types/api';

export type HitlStatusFilter = 'ALL' | 'PENDING_APPROVAL' | 'APPROVED';

interface HitlDecisionCardProps {
  queueStatus: 'loading' | 'ready' | 'error';
  queueError: string | null;
  allDrafts: HitlDraftResponse[];
  statusFilter: HitlStatusFilter;
  selectedDraftId: string | null;
  canMutate: boolean;
  isStreaming: boolean;
  isApproving: boolean;
  approveError: string | null;
  approveResult: HitlApproveResponse | null;
  onFilterChange: (nextFilter: HitlStatusFilter) => void;
  onSelectDraft: (draftId: string) => void;
  onRetryQueue: () => void;
  onApproveDraft: (draftId: string) => Promise<void>;
}

const DEFAULT_BADGE_CLASS = 'border-border-subtle bg-bg-subtle text-text-secondary';

const PRIMARY_STATUS_BADGE: Record<HitlStatus, string> = {
  PENDING_APPROVAL: 'badge-pending',
  APPROVED: 'badge-safe',
  MANUAL_OVERRIDE: 'badge-override',
  REJECTED: 'badge-override',
  STALE_REPLAN_REQUIRED: 'badge-expiring',
};

const NON_PENDING_FOOTER: Record<Exclude<HitlStatus, 'PENDING_APPROVAL'>, { text: string; boxClass: string }> = {
  APPROVED: {
    text: 'Sudah disahkan oleh Manajer Operasional · Tercatat di Audit Log',
    boxClass: 'border-emerald-200 bg-emerald-50 text-emerald-700',
  },
  MANUAL_OVERRIDE: {
    text: 'Disahkan dengan Manual Override · Tercatat di Audit Log',
    boxClass: 'border-danger-200 bg-danger-50 text-danger-700',
  },
  REJECTED: {
    text: 'Draf ditolak oleh Manajer Operasional',
    boxClass: 'border-danger-200 bg-danger-50 text-danger-700',
  },
  STALE_REPLAN_REQUIRED: {
    text: 'Snapshot kedaluwarsa · Perlu perencanaan ulang agen',
    boxClass: 'border-terracotta-200 bg-terracotta-50 text-terracotta-700',
  },
};

function getSecondaryBadgeClass(badge: string): string {
  switch (badge) {
    case 'WASTE_RISK_WARNING':
      return 'badge-waste';
    case 'EXPIRING_SOON':
      return 'badge-expiring';
    case 'REPLAY_MODE':
      return 'badge-replay';
    case 'PENDING_APPROVAL':
      return 'badge-pending';
    case 'SAFE':
    case 'APPROVED':
      return 'badge-safe';
    case 'MANUAL_OVERRIDE':
      return 'badge-override';
    default:
      return DEFAULT_BADGE_CLASS;
  }
}

function formatQty(qty: number, unit: string): string {
  return `${qty.toLocaleString('id-ID', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} ${unit}`;
}

function formatRupiah(amount: number): string {
  return `Rp ${amount.toLocaleString('id-ID')}`;
}

function formatSnapshot(isoTimestamp: string): string {
  const parsed = new Date(isoTimestamp);
  if (Number.isNaN(parsed.getTime())) {
    return isoTimestamp;
  }
  return parsed.toLocaleString('id-ID', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

function buildApproveHeading(result: HitlApproveResponse): string {
  const hasTransfer = Boolean(result.transfer_ticket_id);
  const hasPo = Boolean(result.purchase_order_id);
  if (hasTransfer && hasPo) {
    return 'Keputusan Disahkan: Tiket Transfer & PO Diterbitkan';
  }
  if (hasTransfer) {
    return 'Keputusan Disahkan: Tiket Transfer FEFO Diterbitkan';
  }
  if (hasPo) {
    return 'Keputusan Disahkan: PO Pemasok Diterbitkan';
  }
  return 'Keputusan Disahkan & Tercatat di Audit Log';
}

function ApproveResultBanner({ result }: { result: HitlApproveResponse }) {
  return (
    <div
      role="status"
      className="rounded-md border border-emerald-200 bg-emerald-50 p-4 text-emerald-700"
    >
      <p className="text-sm font-bold" style={{ fontFamily: 'var(--font-display)' }}>
        {buildApproveHeading(result)}
      </p>
      <p className="mt-1 text-xs">{result.message}</p>

      <div className="mt-2.5 flex flex-wrap gap-2 font-mono text-[11px] font-semibold">
        <span className="rounded-sm border border-emerald-200 bg-bg-card px-2 py-0.5">
          Audit: {result.audit_log_id}
        </span>
        {result.transfer_ticket_id && (
          <span className="rounded-sm border border-emerald-200 bg-bg-card px-2 py-0.5">
            Transfer: {result.transfer_ticket_id}
          </span>
        )}
        {result.purchase_order_id && (
          <span className="rounded-sm border border-emerald-200 bg-bg-card px-2 py-0.5">
            PO: {result.purchase_order_id}
          </span>
        )}
        {result.idempotency_key && (
          <span className="rounded-sm border border-emerald-200 bg-bg-card px-2 py-0.5">
            Key: {result.idempotency_key}
          </span>
        )}
      </div>
    </div>
  );
}

function DraftSwitcherList({
  drafts,
  activeDraftId,
  onSelectDraft,
}: {
  drafts: HitlDraftResponse[];
  activeDraftId: string;
  onSelectDraft: (draftId: string) => void;
}) {
  return (
    <div className="border-t border-border-subtle pt-4">
      <p className="mb-2 text-xs font-semibold text-text-secondary">
        Draf Lain dalam Tab Ini ({drafts.length})
      </p>
      <ul className="space-y-1.5">
        {drafts.map((draft) => {
          const isCurrent = draft.draft_id === activeDraftId;
          const badgeClass = PRIMARY_STATUS_BADGE[draft.status] ?? DEFAULT_BADGE_CLASS;
          return (
            <li key={draft.draft_id}>
              <button
                type="button"
                onClick={() => onSelectDraft(draft.draft_id)}
                className={`ledger-focus-ring flex min-h-11 w-full items-center justify-between gap-2 rounded-md border px-3 py-2 text-left text-xs transition-colors ${
                  isCurrent
                    ? 'border-emerald-600 bg-emerald-50 font-semibold text-emerald-700'
                    : 'border-border-subtle bg-bg-subtle text-text-primary hover:bg-bg-inset'
                }`}
              >
                <span className="min-w-0 truncate">
                  {draft.target_branch_name} · {draft.ingredient_name}
                </span>
                <span
                  className={`${badgeClass} inline-flex shrink-0 items-center rounded-sm border px-2 py-0.5 font-mono text-[11px] font-semibold`}
                >
                  {draft.status}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function HitlDecisionCard({
  queueStatus,
  queueError,
  allDrafts,
  statusFilter,
  selectedDraftId,
  canMutate,
  isStreaming,
  isApproving,
  approveError,
  approveResult,
  onFilterChange,
  onSelectDraft,
  onRetryQueue,
  onApproveDraft,
}: HitlDecisionCardProps) {
  const pendingCount = allDrafts.filter((d) => d.status === 'PENDING_APPROVAL').length;
  const approvedCount = allDrafts.filter((d) => d.status === 'APPROVED').length;

  const filteredDrafts = allDrafts.filter((draft) => {
    if (statusFilter === 'ALL') {
      return true;
    }
    return draft.status === statusFilter;
  });

  const activeDraft =
    filteredDrafts.find((draft) => draft.draft_id === selectedDraftId) ??
    filteredDrafts[0] ??
    null;

  const matchingApproveResult =
    approveResult && activeDraft && approveResult.draft.draft_id === activeDraft.draft_id
      ? approveResult
      : null;

  const secondaryBadges = activeDraft
    ? activeDraft.badges.filter((badge) => badge !== activeDraft.status)
    : [];

  const filterTabs: ReadonlyArray<{ key: HitlStatusFilter; label: string }> = [
    { key: 'ALL', label: `Semua (${allDrafts.length})` },
    { key: 'PENDING_APPROVAL', label: `Menunggu (${pendingCount})` },
    { key: 'APPROVED', label: `Disetujui (${approvedCount})` },
  ];

  const nonPendingFooter =
    activeDraft && activeDraft.status !== 'PENDING_APPROVAL'
      ? (NON_PENDING_FOOTER[activeDraft.status] ?? {
          text: `Status draf: ${activeDraft.status}`,
          boxClass: DEFAULT_BADGE_CLASS,
        })
      : null;

  return (
    <section
      aria-labelledby="hitl-panel-heading"
      className="ledger-focal-card border border-border-strong bg-bg-card p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border-subtle pb-4">
        <h2
          id="hitl-panel-heading"
          className="text-lg font-bold text-text-primary"
          style={{ fontFamily: 'var(--font-display)' }}
        >
          Antrean Keputusan HITL
        </h2>

        <div role="tablist" aria-label="Filter status antrean HITL" className="flex flex-wrap gap-1.5">
          {filterTabs.map((tab) => {
            const isSelected = statusFilter === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={isSelected}
                onClick={() => onFilterChange(tab.key)}
                className={`ledger-focus-ring inline-flex min-h-11 items-center rounded-md border px-3 text-xs font-semibold transition-colors sm:min-h-9 ${
                  isSelected
                    ? 'border-emerald-600 bg-emerald-50 text-emerald-700'
                    : 'border-border-subtle bg-bg-subtle text-text-secondary hover:text-text-primary'
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
      </div>

      {queueStatus === 'loading' || (isStreaming && !activeDraft) ? (
        <div className="mt-5 space-y-3" aria-busy="true">
          <p className="text-sm font-medium text-info-700">
            {isStreaming
              ? 'Menunggu agen menyusun draf keputusan HITL...'
              : 'Memuat antrean keputusan HITL...'}
          </p>
          <div className="h-5 w-48 rounded-sm bg-bg-inset" />
          <div className="h-32 w-full rounded-md bg-bg-inset" />
          <div className="h-11 w-full rounded-md bg-bg-inset" />
        </div>
      ) : queueStatus === 'error' ? (
        <div
          role="alert"
          className="mt-5 rounded-md border border-danger-200 bg-danger-50 p-4 text-sm text-danger-700"
        >
          <p className="font-medium">
            {queueError ?? 'Antrean keputusan HITL gagal dimuat dari server.'}
          </p>
          <button
            type="button"
            onClick={onRetryQueue}
            className="ledger-focus-ring mt-3 inline-flex min-h-11 items-center justify-center rounded-md border border-danger-600 bg-bg-card px-4 text-xs font-semibold text-danger-700 transition-colors hover:bg-danger-50 sm:min-h-10"
          >
            Muat Ulang Antrean
          </button>
        </div>
      ) : !activeDraft ? (
        <div className="mt-5 rounded-md bg-bg-subtle px-5 py-10 text-center">
          <p
            className="text-base font-bold text-text-primary"
            style={{ fontFamily: 'var(--font-display)' }}
          >
            {allDrafts.length === 0
              ? 'Belum ada draf keputusan HITL'
              : 'Tidak ada draf pada tab ini'}
          </p>
          <p className="mx-auto mt-1.5 max-w-md text-sm text-text-secondary">
            {allDrafts.length === 0
              ? 'Jalankan salah satu skenario What-If di sisi kiri untuk menghasilkan rekomendasi transfer FEFO dan pengadaan pemasok.'
              : 'Pindah ke tab Semua untuk melihat draf keputusan dengan status lain.'}
          </p>
        </div>
      ) : (
        <div className="mt-5 space-y-4">
          {matchingApproveResult && <ApproveResultBanner result={matchingApproveResult} />}

          {approveError && (
            <div
              role="alert"
              className="rounded-md border border-danger-200 bg-danger-50 px-3.5 py-2.5 text-xs font-medium text-danger-700"
            >
              {approveError}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`${PRIMARY_STATUS_BADGE[activeDraft.status] ?? DEFAULT_BADGE_CLASS} inline-flex items-center rounded-sm border px-2 py-0.5 font-mono text-xs font-semibold`}
            >
              {activeDraft.status}
            </span>
            {secondaryBadges.map((badge) => (
              <span
                key={badge}
                className={`${getSecondaryBadgeClass(badge)} inline-flex items-center rounded-sm border px-2 py-0.5 font-mono text-xs font-semibold`}
              >
                {badge}
              </span>
            ))}
          </div>

          <div className="min-w-0">
            <h3
              className="text-lg font-bold text-text-primary"
              style={{ fontFamily: 'var(--font-display)' }}
            >
              {activeDraft.target_branch_name} · {activeDraft.ingredient_name}
            </h3>
            <p className="ledger-tabular mt-1 font-mono text-xs text-text-secondary">
              Defisit Bersih: {formatQty(activeDraft.net_deficit_qty, activeDraft.ingredient_unit)}{' '}
              · Snapshot: {formatSnapshot(activeDraft.snapshot_timestamp)}
            </p>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3.5">
              <p
                className="text-xs font-bold text-emerald-700"
                style={{ fontFamily: 'var(--font-display)' }}
              >
                Rencana Transfer FEFO
              </p>
              {activeDraft.proposed_transfer_qty > 0 ? (
                <dl className="mt-2.5 space-y-1.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-text-secondary">Asal Cabang</dt>
                    <dd className="min-w-0 truncate font-semibold text-text-primary">
                      {activeDraft.source_branch_name ?? activeDraft.source_branch_id ?? 'Cabang sumber'}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-text-secondary">Batch Terkunci</dt>
                    <dd className="shrink-0 font-mono font-semibold text-text-primary">
                      {activeDraft.locked_batch_id ?? 'Tidak ada'}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-text-secondary">Kuantitas Transfer</dt>
                    <dd className="ledger-tabular shrink-0 font-mono font-semibold text-text-primary">
                      {formatQty(activeDraft.proposed_transfer_qty, activeDraft.ingredient_unit)}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-text-secondary">Estimasi Ongkos</dt>
                    <dd className="ledger-tabular shrink-0 font-mono font-semibold text-text-primary">
                      {formatRupiah(activeDraft.estimated_transfer_cost_idr)}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-text-secondary">Hemat Risiko Waste</dt>
                    <dd className="ledger-tabular shrink-0 font-mono font-bold text-emerald-700">
                      {formatRupiah(activeDraft.saved_waste_value_idr)}
                    </dd>
                  </div>
                </dl>
              ) : (
                <p className="mt-2 text-xs text-text-secondary">
                  Tidak ada batch surplus layak FEFO antar-cabang pada skenario ini.
                </p>
              )}
            </div>

            <div className="rounded-md border border-amber-200 bg-amber-50 p-3.5">
              <p
                className="text-xs font-bold text-amber-700"
                style={{ fontFamily: 'var(--font-display)' }}
              >
                Rencana PO Pemasok
              </p>
              {activeDraft.proposed_po_qty > 0 ? (
                <dl className="mt-2.5 space-y-1.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-text-secondary">Pemasok</dt>
                    <dd className="min-w-0 truncate font-semibold text-text-primary">
                      {activeDraft.proposed_supplier_name ??
                        activeDraft.proposed_supplier_id ??
                        'Pemasok simulasi'}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-text-secondary">Kuantitas PO</dt>
                    <dd className="ledger-tabular shrink-0 font-mono font-semibold text-text-primary">
                      {formatQty(activeDraft.proposed_po_qty, activeDraft.ingredient_unit)}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-text-secondary">Estimasi Biaya PO</dt>
                    <dd className="ledger-tabular shrink-0 font-mono font-semibold text-text-primary">
                      {formatRupiah(activeDraft.estimated_po_cost_idr)}
                    </dd>
                  </div>
                  {activeDraft.waste_risk_warning && (
                    <div className="flex items-center justify-between gap-2">
                      <dt className="text-text-secondary">Peringatan MOQ</dt>
                      <dd className="shrink-0 font-semibold text-amber-700">
                        Risiko surplus umur simpan
                      </dd>
                    </div>
                  )}
                </dl>
              ) : (
                <p className="mt-2 text-xs text-text-secondary">
                  Defisit sudah tertutup penuh oleh transfer FEFO internal tanpa perlu PO baru.
                </p>
              )}
            </div>
          </div>

          <div className="rounded-md bg-bg-subtle p-3.5">
            <p className="text-xs font-bold text-text-secondary">Ringkasan Penalaran Agen</p>
            <p className="mt-1 text-xs leading-relaxed text-text-primary">
              {activeDraft.reasoning_summary}
            </p>
          </div>

          {activeDraft.status === 'PENDING_APPROVAL' ? (
            <div className="space-y-2 pt-1">
              <button
                type="button"
                disabled={!canMutate || isApproving}
                onClick={() => void onApproveDraft(activeDraft.draft_id)}
                className="ledger-focus-ring inline-flex min-h-11 w-full items-center justify-center rounded-md bg-emerald-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-emerald-700 disabled:opacity-55"
              >
                {isApproving ? 'Mengesahkan...' : 'Sahkan Keputusan (Approve)'}
              </button>
              <p className="text-xs text-text-muted">
                Catatan Epik 1: Opsi Edit &amp; Approve serta Reject akan dibuka pada Epik 2
                (E2-S1).
              </p>
            </div>
          ) : (
            nonPendingFooter && (
              <div
                className={`rounded-md border px-3.5 py-2.5 text-xs font-semibold ${nonPendingFooter.boxClass}`}
              >
                {nonPendingFooter.text}
              </div>
            )
          )}

          {filteredDrafts.length > 1 && (
            <DraftSwitcherList
              drafts={filteredDrafts}
              activeDraftId={activeDraft.draft_id}
              onSelectDraft={onSelectDraft}
            />
          )}
        </div>
      )}
    </section>
  );
}
