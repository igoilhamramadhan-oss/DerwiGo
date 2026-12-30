import { useCallback, useEffect, useRef, type RefObject } from 'react';
import { createPortal } from 'react-dom';

import { formatIdr, formatQty } from '../../lib/format';
import type { HitlDraftResponse, OverrideConfirmationDetail } from '../../types/api';

interface ManualOverrideDialogProps {
  isOpen: boolean;
  draft: HitlDraftResponse;
  detail: OverrideConfirmationDetail;
  isSubmitting: boolean;
  serverError: string | null;
  returnFocusRef: RefObject<HTMLButtonElement | null>;
  onCancel: () => void;
  onConfirmOverride: () => Promise<void>;
}

export function ManualOverrideDialog({
  isOpen,
  draft,
  detail,
  isSubmitting,
  serverError,
  returnFocusRef,
  onCancel,
  onConfirmOverride,
}: ManualOverrideDialogProps) {
  const cancelBtnRef = useRef<HTMLButtonElement | null>(null);
  const confirmBtnRef = useRef<HTMLButtonElement | null>(null);

  const closeAndRestoreFocus = useCallback(() => {
    onCancel();
    window.setTimeout(() => {
      const target = returnFocusRef.current;
      if (target && target.isConnected && !target.disabled) {
        target.focus();
      }
    }, 0);
  }, [onCancel, returnFocusRef]);

  useEffect(() => {
    if (!isOpen) {
      return;
    }

    cancelBtnRef.current?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !isSubmitting) {
        event.preventDefault();
        closeAndRestoreFocus();
        return;
      }

      if (event.key === 'Tab') {
        const focusables = [cancelBtnRef.current, confirmBtnRef.current].filter(
          (el): el is HTMLButtonElement => Boolean(el && !el.disabled),
        );
        if (focusables.length === 0) {
          event.preventDefault();
          return;
        }
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        const active = document.activeElement;
        const isInsideDialog = focusables.some((el) => el === active);

        if (!isInsideDialog) {
          event.preventDefault();
          (event.shiftKey ? last : first).focus();
        } else if (event.shiftKey && active === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && active === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, isSubmitting, closeAndRestoreFocus]);

  if (!isOpen) {
    return null;
  }

  const costDelta = detail.new_total_cost_idr - detail.original_total_cost_idr;
  const deltaLabel =
    costDelta > 0
      ? ` (+${formatIdr(costDelta)})`
      : costDelta < 0
        ? ` (-${formatIdr(Math.abs(costDelta))})`
        : '';

  return createPortal(
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center p-4"
      style={{ backgroundColor: 'var(--color-bg-overlay)' }}
    >
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="override-dialog-title"
        className="w-full max-w-xl rounded-xl border-2 border-danger-600 bg-bg-card p-6"
        style={{ boxShadow: 'var(--shadow-modal)' }}
      >
        <span className="badge-override inline-flex items-center rounded-sm border px-2 py-0.5 font-mono text-xs font-semibold">
          KONFIRMASI MANUAL OVERRIDE
        </span>

        <h3
          id="override-dialog-title"
          className="mt-3 text-xl font-extrabold text-text-primary"
          style={{ fontFamily: 'var(--font-display)' }}
        >
          Angka ubahan melewati batas risiko pengadaan
        </h3>

        <p className="mt-1.5 text-sm text-text-secondary">
          Sistem mendeteksi peringatan risiko dari angka ubahan Manajer untuk{' '}
          <span className="font-semibold text-text-primary">
            {draft.target_branch_name} ({draft.ingredient_name})
          </span>
          .
        </p>

        <div className="mt-4 rounded-md border border-danger-200 bg-danger-50 p-3.5 text-xs text-danger-700">
          {detail.risk_reasons.length > 0 ? (
            <ul className="list-disc space-y-1.5 pl-4 font-medium">
              {detail.risk_reasons.map((risk, index) => (
                <li key={`${risk.code}-${index}`}>
                  <span className="font-mono font-bold">[{risk.code}]</span> {risk.message}
                </li>
              ))}
            </ul>
          ) : (
            <p className="font-medium">
              Perubahan kuantitas atau pemasok melampaui batas risiko operasional standar.
            </p>
          )}
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="rounded-md bg-bg-subtle p-3">
            <p className="text-[11px] font-medium text-text-secondary">Estimasi Biaya Awal</p>
            <p className="ledger-tabular mt-1 font-mono text-base font-bold text-text-primary">
              {formatIdr(detail.original_total_cost_idr)}
            </p>
          </div>
          <div className="rounded-md border border-danger-200 bg-danger-50 p-3">
            <p className="text-[11px] font-semibold text-danger-700">
              Estimasi Biaya Baru{deltaLabel}
            </p>
            <p className="ledger-tabular mt-1 font-mono text-base font-bold text-danger-700">
              {formatIdr(detail.new_total_cost_idr)}
            </p>
          </div>
        </div>

        <p className="mt-3 text-xs text-text-secondary">
          {detail.max_consumable_qty !== null && detail.max_consumable_qty > 0 && (
            <span className="ledger-tabular font-mono font-semibold text-text-primary">
              Batas konsumsi aman: {formatQty(detail.max_consumable_qty, draft.ingredient_unit)}.{' '}
            </span>
          )}
          Jika dilanjutkan, keputusan akan disahkan dengan cap{' '}
          <span className="font-mono font-semibold text-danger-700">MANUAL_OVERRIDE</span> di Audit
          Log.
        </p>

        {serverError && (
          <div
            role="alert"
            className="mt-3 rounded-md border border-danger-200 bg-danger-50 px-3 py-2 text-xs font-medium text-danger-700"
          >
            {serverError}
          </div>
        )}

        <div className="mt-5 flex flex-wrap items-center justify-end gap-3 border-t border-border-subtle pt-4">
          <button
            ref={cancelBtnRef}
            type="button"
            disabled={isSubmitting}
            onClick={closeAndRestoreFocus}
            className="ledger-focus-ring inline-flex min-h-11 items-center justify-center rounded-md border border-border-strong bg-bg-card px-4 text-sm font-semibold text-text-primary transition-colors hover:bg-bg-subtle disabled:opacity-55"
          >
            Batal
          </button>
          <button
            ref={confirmBtnRef}
            type="button"
            disabled={isSubmitting}
            onClick={() => void onConfirmOverride()}
            className="ledger-focus-ring inline-flex min-h-11 items-center justify-center rounded-md bg-danger-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-danger-700 disabled:opacity-55"
          >
            {isSubmitting ? 'Mengesahkan Override...' : 'Tetap Sahkan (Manual Override)'}
          </button>
        </div>

        <p className="mt-3 text-right text-xs text-text-muted">
          Tekan tombol Escape atau klik Batal untuk menutup dialog tanpa mengubah draf.
        </p>
      </div>
    </div>,
    document.body,
  );
}
