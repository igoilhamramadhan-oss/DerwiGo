import { useState, type FormEvent } from 'react';

import { formatCooldownWaitLabel } from '../../lib/quota';
import type { HitlDraftResponse, HitlRejectRequest } from '../../types/api';

interface HitlRejectFormProps {
  draft: HitlDraftResponse;
  canMutate: boolean;
  isBusy: boolean;
  isSubmitting: boolean;
  cooldownRemainingSeconds?: number;
  cooldownNotice?: string | null;
  serverError: string | null;
  initialClosePermanently: boolean;
  onSubmitReject: (payload: HitlRejectRequest) => Promise<void>;
  onCancel: () => void;
}

const MIN_REJECT_REASON_LENGTH = 3;
const MAX_REJECT_REASON_LENGTH = 500;
const MAX_AGENT_REPLAN_REJECTS = 2;

export function HitlRejectForm({
  draft,
  canMutate,
  isBusy,
  isSubmitting,
  cooldownRemainingSeconds = 0,
  cooldownNotice = null,
  serverError,
  initialClosePermanently,
  onSubmitReject,
  onCancel,
}: HitlRejectFormProps) {
  const isReplanLimitReached = draft.reject_count >= MAX_AGENT_REPLAN_REJECTS;
  const isRejectCooldownLocked = !isReplanLimitReached && cooldownRemainingSeconds > 0;

  const [rejectReason, setRejectReason] = useState('');
  const [avoidSupplier, setAvoidSupplier] = useState(false);
  const [avoidSourceBranch, setAvoidSourceBranch] = useState(false);
  const [preferFastestLeadTime, setPreferFastestLeadTime] = useState(false);
  const [closePermanently, setClosePermanently] = useState(initialClosePermanently);
  const [validationError, setValidationError] = useState<string | null>(null);

  const trimmedLength = rejectReason.trim().length;

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canMutate || isBusy || isRejectCooldownLocked) {
      return;
    }

    const trimmed = rejectReason.trim();
    if (trimmed.length < MIN_REJECT_REASON_LENGTH) {
      setValidationError(`Alasan koreksi wajib diisi minimal ${MIN_REJECT_REASON_LENGTH} karakter.`);
      return;
    }
    if (trimmed.length > MAX_REJECT_REASON_LENGTH) {
      setValidationError(`Alasan koreksi maksimal ${MAX_REJECT_REASON_LENGTH} karakter.`);
      return;
    }

    setValidationError(null);
    await onSubmitReject({
      reject_reason: trimmed,
      close_permanently: isReplanLimitReached ? closePermanently : false,
      avoid_supplier_id:
        !isReplanLimitReached && avoidSupplier ? draft.proposed_supplier_id : null,
      avoid_source_branch_id:
        !isReplanLimitReached && avoidSourceBranch ? draft.source_branch_id : null,
      prefer_fastest_lead_time: !isReplanLimitReached ? preferFastestLeadTime : false,
    });
  };

  const opportunityLabel = isReplanLimitReached
    ? 'Penolakan ke-3: batas hitung ulang agen habis'
    : `Penolakan ke-${draft.reject_count + 1} dari ${MAX_AGENT_REPLAN_REJECTS} hitung ulang`;

  const submitLabel = isSubmitting
    ? 'Mengirim penolakan...'
    : isRejectCooldownLocked
      ? `${formatCooldownWaitLabel(cooldownRemainingSeconds)} untuk Kirim Penolakan`
      : !isReplanLimitReached
        ? 'Kirim Penolakan & Hitung Ulang'
        : closePermanently
          ? 'Tutup Draf Permanen'
          : 'Lanjut ke Penyesuaian Manual';

  const activeError = validationError ?? serverError;

  return (
    <form
      onSubmit={(e) => void handleSubmit(e)}
      noValidate
      className="space-y-3.5 rounded-md border border-danger-200 bg-bg-subtle p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4
          className="text-sm font-bold text-text-primary"
          style={{ fontFamily: 'var(--font-display)' }}
        >
          Tolak Rekomendasi Agen
        </h4>
        <span className="badge-pending inline-flex items-center rounded-sm border px-2 py-0.5 font-mono text-[11px] font-semibold">
          {opportunityLabel}
        </span>
      </div>

      {cooldownNotice && (
        <div
          role="status"
          className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-700"
        >
          {cooldownNotice}
        </div>
      )}

      {activeError && (
        <div
          role="alert"
          className="rounded-md border border-danger-200 bg-danger-50 px-3 py-2 text-xs font-medium text-danger-700"
        >
          {activeError}
        </div>
      )}

      <div className="space-y-1.5">
        <div className="flex items-center justify-between gap-2">
          <label
            htmlFor="hitl-reject-reason"
            className="block text-xs font-semibold text-text-primary"
          >
            Alasan Koreksi (Wajib)
          </label>
          <span className="ledger-tabular font-mono text-[11px] text-text-muted">
            {trimmedLength}/{MAX_REJECT_REASON_LENGTH}
          </span>
        </div>

        <textarea
          id="hitl-reject-reason"
          rows={3}
          maxLength={MAX_REJECT_REASON_LENGTH}
          disabled={isBusy}
          value={rejectReason}
          onChange={(e) => {
            setRejectReason(e.target.value);
            setValidationError(null);
          }}
          placeholder="Contoh: Pemasok cadangan terlalu lama, cari pengiriman lebih cepat."
          className="ledger-focus-ring w-full rounded-md border border-border-strong bg-bg-card p-3 text-xs leading-relaxed text-text-primary disabled:bg-bg-inset disabled:opacity-65"
        />
      </div>

      {!isReplanLimitReached ? (
        <fieldset className="space-y-2">
          <legend className="text-xs font-semibold text-text-secondary">
            Pilihan Cepat Koreksi Agen (Opsional)
          </legend>

          {draft.proposed_supplier_id && (
            <label
              htmlFor="reject-avoid-supplier"
              className={`flex min-h-11 items-center gap-2.5 rounded-md border px-3 py-2 text-xs transition-colors ${
                avoidSupplier
                  ? 'border-amber-600 bg-amber-50 font-semibold text-text-primary'
                  : 'border-border-subtle bg-bg-card text-text-primary'
              }`}
            >
              <input
                id="reject-avoid-supplier"
                type="checkbox"
                checked={avoidSupplier}
                disabled={isBusy}
                onChange={(e) => setAvoidSupplier(e.target.checked)}
                className="h-4 w-4 accent-emerald-600"
              />
              <span>
                Hindari pemasok ini ({draft.proposed_supplier_name ?? draft.proposed_supplier_id})
              </span>
            </label>
          )}

          {draft.source_branch_id && (
            <label
              htmlFor="reject-avoid-branch"
              className={`flex min-h-11 items-center gap-2.5 rounded-md border px-3 py-2 text-xs transition-colors ${
                avoidSourceBranch
                  ? 'border-amber-600 bg-amber-50 font-semibold text-text-primary'
                  : 'border-border-subtle bg-bg-card text-text-primary'
              }`}
            >
              <input
                id="reject-avoid-branch"
                type="checkbox"
                checked={avoidSourceBranch}
                disabled={isBusy}
                onChange={(e) => setAvoidSourceBranch(e.target.checked)}
                className="h-4 w-4 accent-emerald-600"
              />
              <span>
                Hindari cabang donor ini ({draft.source_branch_name ?? draft.source_branch_id})
              </span>
            </label>
          )}

          <label
            htmlFor="reject-prefer-fastest"
            className={`flex min-h-11 items-center gap-2.5 rounded-md border px-3 py-2 text-xs transition-colors ${
              preferFastestLeadTime
                ? 'border-amber-600 bg-amber-50 font-semibold text-text-primary'
                : 'border-border-subtle bg-bg-card text-text-primary'
            }`}
          >
            <input
              id="reject-prefer-fastest"
              type="checkbox"
              checked={preferFastestLeadTime}
              disabled={isBusy}
              onChange={(e) => setPreferFastestLeadTime(e.target.checked)}
              className="h-4 w-4 accent-emerald-600"
            />
            <span>Utamakan pemasok dengan pengiriman tercepat</span>
          </label>
        </fieldset>
      ) : (
        <div className="space-y-2">
          <p className="text-xs text-text-secondary">
            Batas 2x hitung ulang agen sudah terpakai. Kirim untuk membuka penyesuaian manual, atau
            centang opsi di bawah jika ingin membatalkan pesanan sepenuhnya.
          </p>
          <label
            htmlFor="reject-close-permanently"
            className={`flex min-h-11 items-center gap-2.5 rounded-md border px-3 py-2 text-xs transition-colors ${
              closePermanently
                ? 'border-danger-600 bg-danger-50 font-semibold text-danger-700'
                : 'border-border-subtle bg-bg-card text-text-primary'
            }`}
          >
            <input
              id="reject-close-permanently"
              type="checkbox"
              checked={closePermanently}
              disabled={isBusy}
              onChange={(e) => setClosePermanently(e.target.checked)}
              className="h-4 w-4 accent-danger-600"
            />
            <span>Tutup draf ini secara permanen (tanpa membuat pesanan/transfer)</span>
          </label>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 pt-1">
        <button
          type="submit"
          disabled={!canMutate || isBusy || isRejectCooldownLocked}
          className="ledger-tabular ledger-focus-ring inline-flex min-h-11 flex-1 items-center justify-center rounded-md bg-danger-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-danger-700 disabled:opacity-55"
        >
          {submitLabel}
        </button>
        <button
          type="button"
          disabled={isBusy}
          onClick={onCancel}
          className="ledger-focus-ring inline-flex min-h-11 items-center justify-center rounded-md border border-border-strong bg-bg-card px-4 text-sm font-semibold text-text-primary transition-colors hover:bg-bg-inset disabled:opacity-55"
        >
          Batal
        </button>
      </div>
    </form>
  );
}
