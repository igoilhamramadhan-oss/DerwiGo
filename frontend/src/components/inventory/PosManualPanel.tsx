import { useEffect, useState, type FormEvent } from 'react';

import { recordManualSale } from '../../lib/api';
import { formatQty, formatTimestampShort } from '../../lib/format';
import type {
  BranchSummary,
  IngredientResponse,
  SalesLogItem,
} from '../../types/api';

interface PosManualPanelProps {
  branches: BranchSummary[];
  ingredients: IngredientResponse[];
  salesLogs: SalesLogItem[];
  defaultBranchId: string;
  defaultIngredientId: string;
  sessionActive: boolean;
  sessionToken: string | null;
  onSaleSuccess: () => Promise<void>;
  onJumpToBatches: () => void;
}

export function PosManualPanel({
  branches,
  ingredients,
  salesLogs,
  defaultBranchId,
  defaultIngredientId,
  sessionActive,
  sessionToken,
  onSaleSuccess,
  onJumpToBatches,
}: PosManualPanelProps) {
  const [branchId, setBranchId] = useState<string>(defaultBranchId || branches[0]?.id || '');
  const [ingredientId, setIngredientId] = useState<string>(
    defaultIngredientId || ingredients[0]?.id || '',
  );
  const [qtyUsed, setQtyUsed] = useState<string>('1');
  const [note, setNote] = useState<string>('');
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!branchId && branches.length > 0) {
      setBranchId(defaultBranchId || branches[0].id);
    }
  }, [branchId, branches, defaultBranchId]);

  useEffect(() => {
    if (!ingredientId && ingredients.length > 0) {
      setIngredientId(defaultIngredientId || ingredients[0].id);
    }
  }, [ingredientId, ingredients, defaultIngredientId]);

  const branchNameById = new Map(branches.map((b) => [b.id, b.name]));
  const ingredientById = new Map(ingredients.map((i) => [i.id, i]));

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setErrorMessage(null);
    setSuccessMessage(null);

    const parsedQty = Number(qtyUsed);
    if (!branchId || !ingredientId || !Number.isFinite(parsedQty) || parsedQty <= 0) {
      setErrorMessage('Pilih cabang, bahan baku, dan isi jumlah terpakai lebih besar dari 0.');
      return;
    }

    setSubmitting(true);
    const result = await recordManualSale(
      {
        branch_id: branchId,
        ingredient_id: ingredientId,
        qty_used: parsedQty,
        note: note.trim() ? note.trim() : null,
      },
      sessionToken,
    );
    setSubmitting(false);

    if (!result.ok) {
      setErrorMessage(result.message);
      return;
    }

    setSuccessMessage(
      `Penjualan POS berhasil dicatat (${formatQty(result.data.sale.qty_used, ingredientById.get(result.data.sale.ingredient_id)?.unit)}) dan stok batch tertua (FEFO) telah dipotong.`,
    );
    setNote('');
    await onSaleSuccess();
  };

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      <section className="ledger-card border border-border-subtle bg-bg-card p-5 lg:col-span-5">
        <h2
          className="text-lg font-bold text-text-primary"
          style={{ fontFamily: 'var(--font-display)' }}
        >
          Simulasi Penjualan POS Manual
        </h2>
        <p className="mt-1 text-sm text-text-secondary">
          Setiap transaksi memotong stok dari batch kedaluwarsa terdekat (FEFO) secara atomik.
        </p>

        {!sessionActive && (
          <div className="ledger-panel mt-4 border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-700">
            Aktifkan Sesi Demo (1-Klik) di bilah atas untuk mencatat simulasi penjualan POS.
          </div>
        )}

        {errorMessage && (
          <div
            role="alert"
            className="ledger-panel mt-4 border border-danger-200 bg-danger-50 px-3.5 py-2.5 text-sm text-danger-700"
          >
            {errorMessage}
          </div>
        )}

        {successMessage && (
          <div className="ledger-panel mt-4 space-y-2 border border-emerald-200 bg-emerald-50 px-3.5 py-3 text-sm text-emerald-700">
            <p>{successMessage}</p>
            <button
              type="button"
              onClick={onJumpToBatches}
              className="ledger-focus-ring inline-flex min-h-9 cursor-pointer items-center justify-center rounded-md border border-emerald-600 bg-bg-card px-3 text-xs font-semibold text-emerald-700 hover:bg-emerald-50"
            >
              Lihat di Tab Batch FEFO
            </button>
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-4">
          <div>
            <label htmlFor="pos-branch" className="block text-xs font-semibold text-text-secondary">
              Cabang
            </label>
            <select
              id="pos-branch"
              value={branchId}
              onChange={(e) => setBranchId(e.target.value)}
              className="ledger-focus-ring mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 text-sm text-text-primary"
            >
              {branches.map((branch) => (
                <option key={branch.id} value={branch.id}>
                  {branch.code} — {branch.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="pos-ingredient"
              className="block text-xs font-semibold text-text-secondary"
            >
              Bahan Baku
            </label>
            <select
              id="pos-ingredient"
              value={ingredientId}
              onChange={(e) => setIngredientId(e.target.value)}
              className="ledger-focus-ring mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 text-sm text-text-primary"
            >
              {ingredients.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name} ({item.unit})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="pos-qty" className="block text-xs font-semibold text-text-secondary">
              Jumlah Terpakai
            </label>
            <input
              id="pos-qty"
              type="number"
              step="0.01"
              min="0.01"
              value={qtyUsed}
              onChange={(e) => setQtyUsed(e.target.value)}
              className="ledger-focus-ring ledger-tabular mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 font-mono text-sm text-text-primary"
              required
            />
          </div>

          <div>
            <label htmlFor="pos-note" className="block text-xs font-semibold text-text-secondary">
              Catatan (opsional)
            </label>
            <input
              id="pos-note"
              type="text"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Contoh: Lonjakan makan siang"
              className="ledger-focus-ring mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 text-sm text-text-primary"
            />
          </div>

          <button
            type="submit"
            disabled={!sessionActive || submitting}
            className="ledger-focus-ring inline-flex min-h-11 w-full cursor-pointer items-center justify-center rounded-md bg-emerald-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:bg-bg-inset disabled:text-text-muted"
          >
            {submitting ? 'Menyimpan…' : 'Catat Penjualan POS'}
          </button>
        </form>
      </section>

      <section className="ledger-card overflow-hidden border border-border-subtle bg-bg-card lg:col-span-7">
        <div className="border-b border-border-subtle px-5 py-4">
          <h2
            className="text-lg font-bold text-text-primary"
            style={{ fontFamily: 'var(--font-display)' }}
          >
            Riwayat Penjualan POS Terbaru
          </h2>
          <p className="mt-0.5 text-sm text-text-secondary">
            Daftar transaksi penjualan yang memotong stok per cabang.
          </p>
        </div>

        {salesLogs.length === 0 ? (
          <div className="p-6 text-center text-sm text-text-secondary">
            Belum ada riwayat penjualan POS untuk filter yang dipilih.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[540px] border-collapse text-left text-sm">
              <thead className="bg-bg-subtle text-xs font-semibold uppercase tracking-wide text-text-muted">
                <tr>
                  <th className="px-5 py-3">Waktu</th>
                  <th className="px-4 py-3">Cabang</th>
                  <th className="px-4 py-3">Bahan Baku</th>
                  <th className="px-4 py-3 text-right">Jumlah</th>
                  <th className="px-5 py-3">Catatan</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {salesLogs.map((log) => {
                  const ingredient = ingredientById.get(log.ingredient_id);
                  return (
                    <tr key={log.id} className="hover:bg-bg-subtle/60">
                      <td className="ledger-tabular px-5 py-3 font-mono text-xs text-text-muted">
                        {formatTimestampShort(log.recorded_at)}
                      </td>
                      <td className="px-4 py-3 text-text-secondary">
                        {branchNameById.get(log.branch_id) ?? log.branch_id}
                      </td>
                      <td className="px-4 py-3 font-medium text-text-primary">
                        {ingredient?.name ?? log.ingredient_id}
                      </td>
                      <td className="ledger-tabular px-4 py-3 text-right font-mono font-semibold text-text-primary">
                        {formatQty(log.qty_used, ingredient?.unit)}
                      </td>
                      <td className="px-5 py-3 text-text-secondary">{log.note ?? '-'}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
