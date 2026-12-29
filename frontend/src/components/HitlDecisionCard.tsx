import { formatIdr, formatQty, formatTimestampShort } from '../lib/format';
import type { ReferenceMaps } from '../lib/format';
import type { HitlDraft } from '../types/api';
import StatusBadge from './StatusBadge';

export interface HitlDecisionCardProps {
  draft: HitlDraft | null;
  refs: ReferenceMaps;
  isLoading: boolean;
  demoSessionActive: boolean;
  isApproving: boolean;
  errorMessage: string | null;
  successMessage: string | null;
  onApprove: (draftId: string) => void;
}

export default function HitlDecisionCard({
  draft,
  refs,
  isLoading,
  demoSessionActive,
  isApproving,
  errorMessage,
  successMessage,
  onApprove,
}: HitlDecisionCardProps) {
  if (isLoading) {
    return (
      <section
        aria-label="Kartu Keputusan HITL"
        className="ledger-card min-h-80 animate-pulse border border-border-subtle bg-bg-inset p-6"
      />
    );
  }

  if (!draft) {
    return (
      <section
        aria-label="Kartu Keputusan HITL"
        className="ledger-card flex min-h-80 flex-col justify-center border border-border-subtle bg-bg-card p-6 text-center"
      >
        <h2
          className="text-lg font-bold text-text-primary"
          style={{ fontFamily: 'var(--font-display)' }}
        >
          Kartu Keputusan HITL
        </h2>
        <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-text-secondary">
          Belum ada rekomendasi yang menunggu keputusan. Jalankan salah satu skenario What-If untuk memulai evaluasi agen.
        </p>
      </section>
    );
  }

  const targetBranch = refs.branches.get(draft.target_branch_id);
  const sourceBranch = draft.source_branch_id
    ? refs.branches.get(draft.source_branch_id)
    : undefined;
  const ingredient = refs.ingredients.get(draft.ingredient_id);
  const supplier = draft.proposed_supplier_id
    ? refs.suppliers.get(draft.proposed_supplier_id)
    : undefined;

  const unit = ingredient?.unit;
  const targetLabel = targetBranch ? targetBranch.name : draft.target_branch_id;
  const sourceLabel = sourceBranch
    ? sourceBranch.name
    : draft.source_branch_id ?? '-';
  const ingredientLabel = ingredient ? ingredient.name : draft.ingredient_id;
  const supplierLabel = supplier
    ? supplier.name
    : draft.proposed_supplier_id ?? '-';

  const isPending = draft.status === 'PENDING_APPROVAL';
  const canApprove = demoSessionActive && isPending && !isApproving;
  const badgesToShow = Array.from(
    new Set([
      draft.status,
      ...draft.badges,
      ...(draft.waste_risk_warning ? (['WASTE_RISK_WARNING'] as const) : []),
    ]),
  );

  return (
    <section
      aria-label="Kartu Keputusan HITL"
      className="ledger-card border border-border-subtle bg-bg-card p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border-subtle pb-4">
        <div>
          <p className="text-xs font-semibold text-text-muted">
            Gerbang Persetujuan Manusia
          </p>
          <h2
            className="mt-1 text-xl font-bold text-text-primary"
            style={{ fontFamily: 'var(--font-display)' }}
          >
            {ingredientLabel}
          </h2>
          <p className="mt-0.5 text-sm text-text-secondary">
            Tujuan: <span className="font-semibold text-text-primary">{targetLabel}</span>
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {badgesToShow.map((badge) => (
            <StatusBadge key={badge} status={badge} />
          ))}
        </div>
      </div>

      {errorMessage && (
        <div
          role="alert"
          className="ledger-panel mt-4 border border-danger-200 bg-danger-50 px-4 py-3 text-sm font-medium text-danger-700"
        >
          {errorMessage}
        </div>
      )}

      {successMessage && (
        <div
          role="status"
          className="ledger-panel mt-4 border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-700"
        >
          {successMessage}
        </div>
      )}

      <div className="ledger-tabular mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="ledger-panel border border-border-subtle bg-bg-subtle p-4">
          <p className="text-xs font-semibold text-text-muted uppercase">
            Opsi 1 · Transfer FEFO Internal
          </p>
          <p className="mt-1.5 text-lg font-bold text-text-primary">
            {formatQty(draft.proposed_transfer_qty, unit)}
          </p>
          <dl className="mt-2 space-y-1 text-xs text-text-secondary">
            <div className="flex justify-between gap-2">
              <dt>Asal cabang</dt>
              <dd className="font-medium text-text-primary">{sourceLabel}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt>Batch terkunci</dt>
              <dd className="font-mono text-text-primary">{draft.locked_batch_id ?? '-'}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt>Biaya transfer</dt>
              <dd className="font-semibold text-text-primary">
                {formatIdr(draft.estimated_transfer_cost_idr)}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt>Nilai bahan terselamatkan</dt>
              <dd className="font-semibold text-emerald-700">
                {formatIdr(draft.saved_waste_value_idr)}
              </dd>
            </div>
          </dl>
        </div>

        <div className="ledger-panel border border-border-subtle bg-bg-subtle p-4">
          <p className="text-xs font-semibold text-text-muted uppercase">
            Opsi 2 · PO Pemasok Cadangan
          </p>
          <p className="mt-1.5 text-lg font-bold text-text-primary">
            {formatQty(draft.proposed_po_qty, unit)}
          </p>
          <dl className="mt-2 space-y-1 text-xs text-text-secondary">
            <div className="flex justify-between gap-2">
              <dt>Pemasok</dt>
              <dd className="font-medium text-text-primary">{supplierLabel}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt>Defisit bersih</dt>
              <dd className="font-medium text-text-primary">
                {formatQty(draft.net_deficit_qty, unit)}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt>Estimasi biaya PO</dt>
              <dd className="font-semibold text-text-primary">
                {formatIdr(draft.estimated_po_cost_idr)}
              </dd>
            </div>
          </dl>
        </div>
      </div>

      {draft.reasoning_summary && (
        <div className="ledger-panel mt-4 border border-border-subtle bg-bg-canvas px-4 py-3 text-sm leading-relaxed text-text-secondary">
          <p className="text-xs font-semibold text-text-muted uppercase">Ringkasan Analisis Agen</p>
          <p className="mt-1 text-text-primary">{draft.reasoning_summary}</p>
        </div>
      )}

      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-border-subtle pt-4">
        <p className="ledger-mono-num text-xs text-text-muted">
          Snapshot: {formatTimestampShort(draft.snapshot_timestamp)}
        </p>

        <button
          type="button"
          disabled={!canApprove}
          onClick={() => onApprove(draft.draft_id)}
          className="ledger-btn-lg ledger-focus-ring inline-flex cursor-pointer items-center justify-center bg-emerald-600 px-6 text-sm font-semibold text-text-inverse transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-55"
        >
          {isApproving ? 'Memproses...' : isPending ? 'Approve' : 'Sudah Disetujui'}
        </button>
      </div>
    </section>
  );
}
