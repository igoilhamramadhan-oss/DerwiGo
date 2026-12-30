import { useEffect, useState, type FormEvent, type RefObject } from 'react';

import { fetchSuppliers } from '../../lib/api';
import { formatIdr, formatQty } from '../../lib/format';
import type {
  HitlDraftResponse,
  HitlEditApproveRequest,
  SupplierResponse,
} from '../../types/api';

interface HitlEditFormProps {
  draft: HitlDraftResponse;
  apiBaseUrl: string;
  canMutate: boolean;
  isBusy: boolean;
  isSubmitting: boolean;
  serverError: string | null;
  submitBtnRef: RefObject<HTMLButtonElement | null>;
  onSubmitEdit: (payload: HitlEditApproveRequest) => Promise<void>;
  onOpenClosePermanently: () => void;
  onCancel: () => void;
}

const MANUAL_FALLBACK_REJECT_COUNT = 3;
const MAX_QTY_LIMIT = 99_999_999.99;
const NON_NEGATIVE_TWO_DECIMAL_PATTERN = /^\d+(?:\.\d{1,2})?$/;

function parseNonNegativeQty(
  raw: string,
): { ok: true; value: number } | { ok: false; message: string } {
  const trimmed = raw.trim();
  if (!trimmed) {
    return {
      ok: false,
      message: 'Kuantitas transfer dan PO wajib diisi (isi 0 jika tidak digunakan).',
    };
  }
  const parsed = Number(trimmed);
  if (!Number.isFinite(parsed) || parsed < 0) {
    return {
      ok: false,
      message: 'Kuantitas transfer dan PO harus berupa angka non-negatif.',
    };
  }
  if (!NON_NEGATIVE_TWO_DECIMAL_PATTERN.test(trimmed)) {
    return {
      ok: false,
      message: 'Kuantitas transfer dan PO maksimal 2 angka di belakang koma (contoh: 7.50).',
    };
  }
  if (parsed > MAX_QTY_LIMIT) {
    return {
      ok: false,
      message: 'Kuantitas melebihi batas maksimum yang diizinkan (99.999.999,99).',
    };
  }
  return { ok: true, value: parsed };
}

export function HitlEditForm({
  draft,
  apiBaseUrl,
  canMutate,
  isBusy,
  isSubmitting,
  serverError,
  submitBtnRef,
  onSubmitEdit,
  onOpenClosePermanently,
  onCancel,
}: HitlEditFormProps) {
  const hasDonorBatch = Boolean(draft.locked_batch_id && draft.source_branch_id);
  const isManualFallbackMode = draft.reject_count >= MANUAL_FALLBACK_REJECT_COUNT;

  const [transferQtyInput, setTransferQtyInput] = useState<string>(() =>
    hasDonorBatch ? String(draft.proposed_transfer_qty) : '0',
  );
  const [poQtyInput, setPoQtyInput] = useState<string>(() => String(draft.proposed_po_qty));
  const [selectedSupplierId, setSelectedSupplierId] = useState<string>(
    () => draft.proposed_supplier_id ?? '',
  );
  const [validationError, setValidationError] = useState<string | null>(null);

  const [suppliers, setSuppliers] = useState<SupplierResponse[]>([]);
  const [suppliersStatus, setSuppliersStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [suppliersError, setSuppliersError] = useState<string | null>(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setSuppliersStatus('loading');
    setSuppliersError(null);

    void fetchSuppliers(draft.ingredient_id, apiBaseUrl).then((result) => {
      if (cancelled) {
        return;
      }
      if (!result.ok) {
        setSuppliersStatus('error');
        setSuppliersError(result.message);
        return;
      }
      setSuppliers(result.data);
      setSuppliersStatus('ready');
    });

    return () => {
      cancelled = true;
    };
  }, [draft.ingredient_id, apiBaseUrl, reloadNonce]);

  const hasDraftSupplierInCatalog = Boolean(
    draft.proposed_supplier_id && suppliers.some((s) => s.id === draft.proposed_supplier_id),
  );

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canMutate || isBusy) {
      return;
    }

    const parsedTransfer = hasDonorBatch
      ? parseNonNegativeQty(transferQtyInput)
      : { ok: true as const, value: 0 };
    if (!parsedTransfer.ok) {
      setValidationError(parsedTransfer.message);
      return;
    }

    const parsedPo = parseNonNegativeQty(poQtyInput);
    if (!parsedPo.ok) {
      setValidationError(parsedPo.message);
      return;
    }

    const transferQty = parsedTransfer.value;
    const poQty = parsedPo.value;

    if (transferQty + poQty <= 0) {
      setValidationError('Minimal salah satu kuantitas transfer atau PO harus lebih dari 0.');
      return;
    }

    if (poQty > 0 && !selectedSupplierId) {
      setValidationError('Pilih pemasok PO terlebih dahulu ketika kuantitas PO lebih dari 0.');
      return;
    }

    setValidationError(null);
    await onSubmitEdit({
      proposed_transfer_qty: transferQty,
      proposed_po_qty: poQty,
      proposed_supplier_id: poQty > 0 ? selectedSupplierId : null,
      confirm_override: false,
    });
  };

  const activeError = validationError ?? serverError;

  return (
    <form
      onSubmit={(e) => void handleSubmit(e)}
      noValidate
      className="space-y-3.5 rounded-md border border-border-strong bg-bg-subtle p-4"
    >
      {isManualFallbackMode && (
        <div
          role="status"
          className="rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-700"
        >
          <p className="font-bold" style={{ fontFamily: 'var(--font-display)' }}>
            Batas 2x hitung ulang agen telah habis.
          </p>
          <p className="mt-1">
            Sesuaikan angka pengadaan secara manual di bawah ini, atau pilih Tutup Draf Permanen
            bila tidak jadi memesan.
          </p>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4
          className="text-sm font-bold text-text-primary"
          style={{ fontFamily: 'var(--font-display)' }}
        >
          Sesuaikan Rencana Pengadaan
        </h4>
        <span className="font-mono text-[11px] text-text-muted">
          Harga &amp; risiko dihitung ulang di server
        </span>
      </div>

      {activeError && (
        <div
          role="alert"
          className="rounded-md border border-danger-200 bg-danger-50 px-3 py-2 text-xs font-medium text-danger-700"
        >
          {activeError}
        </div>
      )}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <label
            htmlFor="hitl-edit-transfer"
            className="block text-xs font-semibold text-text-primary"
          >
            Kuantitas Transfer FEFO ({draft.ingredient_unit})
          </label>
          <input
            id="hitl-edit-transfer"
            type="number"
            min="0"
            step="0.01"
            value={transferQtyInput}
            disabled={!hasDonorBatch || isBusy}
            onChange={(e) => {
              setTransferQtyInput(e.target.value);
              setValidationError(null);
            }}
            className="ledger-focus-ring ledger-tabular min-h-11 w-full rounded-md border border-border-strong bg-bg-card px-3 font-mono text-sm text-text-primary disabled:bg-bg-inset disabled:opacity-65 sm:min-h-10"
          />
          <p className="text-[11px] text-text-muted">
            {hasDonorBatch
              ? `Batch donor terkunci: ${draft.locked_batch_id} (${draft.source_branch_name ?? draft.source_branch_id})`
              : 'Tidak ada batch donor terkunci pada draf ini; penyesuaian berlaku pada PO pemasok.'}
          </p>
        </div>

        <div className="space-y-1">
          <label htmlFor="hitl-edit-po" className="block text-xs font-semibold text-text-primary">
            Kuantitas PO Pemasok ({draft.ingredient_unit})
          </label>
          <input
            id="hitl-edit-po"
            type="number"
            min="0"
            step="0.01"
            value={poQtyInput}
            disabled={isBusy}
            onChange={(e) => {
              setPoQtyInput(e.target.value);
              setValidationError(null);
            }}
            className="ledger-focus-ring ledger-tabular min-h-11 w-full rounded-md border border-border-strong bg-bg-card px-3 font-mono text-sm text-text-primary disabled:bg-bg-inset disabled:opacity-65 sm:min-h-10"
          />
          <p className="text-[11px] text-text-muted">
            Isi 0 jika kebutuhan ditutup penuh oleh transfer FEFO.
          </p>
        </div>
      </div>

      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <label
            htmlFor="hitl-edit-supplier"
            className="block text-xs font-semibold text-text-primary"
          >
            Pemasok PO
          </label>
          {suppliersStatus === 'loading' && (
            <span className="text-[11px] text-info-700">Memuat daftar pemasok...</span>
          )}
        </div>

        <select
          id="hitl-edit-supplier"
          value={selectedSupplierId}
          disabled={isBusy}
          onChange={(e) => {
            setSelectedSupplierId(e.target.value);
            setValidationError(null);
          }}
          className="ledger-focus-ring ledger-tabular min-h-11 w-full rounded-md border border-border-strong bg-bg-card px-3 text-xs font-medium text-text-primary disabled:bg-bg-inset disabled:opacity-65 sm:min-h-10"
        >
          <option value="">Pilih pemasok PO...</option>
          {draft.proposed_supplier_id && !hasDraftSupplierInCatalog && (
            <option value={draft.proposed_supplier_id}>
              {draft.proposed_supplier_name ?? draft.proposed_supplier_id} (Pemasok bawaan draf)
            </option>
          )}
          {suppliers.map((supplier) => {
            const moqText =
              supplier.moq_qty > 0
                ? `MOQ ${formatQty(supplier.moq_qty, draft.ingredient_unit)}`
                : 'Tanpa MOQ';
            return (
              <option key={supplier.id} value={supplier.id}>
                {supplier.name} ({supplier.tier}) · {formatIdr(supplier.unit_price_idr)}/
                {draft.ingredient_unit} · {moqText} · {supplier.lead_time_hours} jam
              </option>
            );
          })}
        </select>

        {suppliersStatus === 'error' && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">
            <span>{suppliersError ?? 'Daftar pemasok gagal dimuat dari server.'}</span>
            <button
              type="button"
              onClick={() => setReloadNonce((n) => n + 1)}
              className="ledger-focus-ring inline-flex min-h-11 items-center rounded-md border border-amber-600 bg-bg-card px-2.5 text-xs font-semibold text-amber-700 hover:bg-amber-50 sm:min-h-9"
            >
              Muat Ulang Daftar Pemasok
            </button>
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2 pt-1">
        <button
          ref={submitBtnRef}
          type="submit"
          disabled={!canMutate || isBusy}
          className="ledger-focus-ring inline-flex min-h-11 flex-1 items-center justify-center rounded-md bg-emerald-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-emerald-700 disabled:opacity-55"
        >
          {isSubmitting ? 'Menyimpan perubahan...' : 'Simpan & Sahkan Perubahan'}
        </button>

        <button
          type="button"
          disabled={isBusy}
          onClick={onCancel}
          className="ledger-focus-ring inline-flex min-h-11 items-center justify-center rounded-md border border-border-strong bg-bg-card px-4 text-sm font-semibold text-text-primary transition-colors hover:bg-bg-inset disabled:opacity-55"
        >
          Batal
        </button>

        {isManualFallbackMode && (
          <button
            type="button"
            disabled={!canMutate || isBusy}
            onClick={onOpenClosePermanently}
            className="ledger-focus-ring inline-flex min-h-11 items-center justify-center rounded-md border border-danger-600 bg-bg-card px-4 text-sm font-semibold text-danger-700 transition-colors hover:bg-danger-50 disabled:opacity-55"
          >
            Tutup Draf Permanen
          </button>
        )}
      </div>
    </form>
  );
}
