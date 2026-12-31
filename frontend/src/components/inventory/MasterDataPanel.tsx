import { useState, type FormEvent } from 'react';

import {
  createBranch,
  createIngredient,
  createSupplier,
  deleteBranch,
  deleteIngredient,
  deleteSupplier,
  updateBranch,
  updateIngredient,
  updateSupplier,
} from '../../lib/api';
import { formatIdr, formatQty } from '../../lib/format';
import type {
  BranchSummary,
  IngredientResponse,
  SupplierResponse,
  SupplierTier,
} from '../../types/api';

type EntityTab = 'branches' | 'ingredients' | 'suppliers';

interface DeleteTarget {
  entity: EntityTab;
  id: string;
  label: string;
}

interface MasterDataPanelProps {
  branches: BranchSummary[];
  ingredients: IngredientResponse[];
  suppliers: SupplierResponse[];
  sessionActive: boolean;
  sessionToken: string | null;
  onMutated: () => Promise<void>;
}

const ENTITY_TABS: { key: EntityTab; label: string }[] = [
  { key: 'branches', label: 'Cabang' },
  { key: 'ingredients', label: 'Bahan Baku' },
  { key: 'suppliers', label: 'Pemasok' },
];

export function MasterDataPanel({
  branches,
  ingredients,
  suppliers,
  sessionActive,
  sessionToken,
  onMutated,
}: MasterDataPanelProps) {
  const [entityTab, setEntityTab] = useState<EntityTab>('branches');
  const [formOpen, setFormOpen] = useState<boolean>(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<DeleteTarget | null>(null);
  const [conflictMessage, setConflictMessage] = useState<string | null>(null);

  // Branch form fields
  const [branchCode, setBranchCode] = useState('');
  const [branchName, setBranchName] = useState('');
  const [branchLocation, setBranchLocation] = useState('');
  const [branchTransferCost, setBranchTransferCost] = useState('25000');

  // Ingredient form fields
  const [ingSku, setIngSku] = useState('');
  const [ingName, setIngName] = useState('');
  const [ingUnit, setIngUnit] = useState('kg');
  const [ingShelfLife, setIngShelfLife] = useState('48');
  const [ingSafetyStock, setIngSafetyStock] = useState('5');
  const [ingUnitCost, setIngUnitCost] = useState('50000');

  // Supplier form fields
  const [supName, setSupName] = useState('');
  const [supTier, setSupTier] = useState<SupplierTier>('PRIMARY');
  const [supIngredientId, setSupIngredientId] = useState('');
  const [supUnitPrice, setSupUnitPrice] = useState('0');
  const [supMultiplier, setSupMultiplier] = useState('1.00');
  const [supMoq, setSupMoq] = useState('5');
  const [supLeadTime, setSupLeadTime] = useState('12');

  const closeForm = () => {
    setFormOpen(false);
    setEditingId(null);
    setErrorMessage(null);
  };

  const openCreateBranch = () => {
    setEditingId(null);
    setBranchCode('');
    setBranchName('');
    setBranchLocation('');
    setBranchTransferCost('25000');
    setErrorMessage(null);
    setSuccessMessage(null);
    setFormOpen(true);
  };

  const openEditBranch = (branch: BranchSummary) => {
    setEditingId(branch.id);
    setBranchCode(branch.code);
    setBranchName(branch.name);
    setBranchLocation(branch.location);
    setBranchTransferCost(String(branch.transfer_cost_base_idr));
    setErrorMessage(null);
    setSuccessMessage(null);
    setFormOpen(true);
  };

  const openCreateIngredient = () => {
    setEditingId(null);
    setIngSku('');
    setIngName('');
    setIngUnit('kg');
    setIngShelfLife('48');
    setIngSafetyStock('5');
    setIngUnitCost('50000');
    setErrorMessage(null);
    setSuccessMessage(null);
    setFormOpen(true);
  };

  const openEditIngredient = (item: IngredientResponse) => {
    setEditingId(item.id);
    setIngSku(item.sku);
    setIngName(item.name);
    setIngUnit(item.unit);
    setIngShelfLife(String(item.default_shelf_life_hours));
    setIngSafetyStock(String(item.safety_stock_qty));
    setIngUnitCost(String(item.unit_cost_idr));
    setErrorMessage(null);
    setSuccessMessage(null);
    setFormOpen(true);
  };

  const openCreateSupplier = () => {
    setEditingId(null);
    setSupName('');
    setSupTier('PRIMARY');
    setSupIngredientId('');
    setSupUnitPrice('0');
    setSupMultiplier('1.00');
    setSupMoq('5');
    setSupLeadTime('12');
    setErrorMessage(null);
    setSuccessMessage(null);
    setFormOpen(true);
  };

  const openEditSupplier = (item: SupplierResponse) => {
    setEditingId(item.id);
    setSupName(item.name);
    setSupTier(item.tier);
    setSupIngredientId(item.ingredient_id ?? '');
    setSupUnitPrice(String(item.unit_price_idr));
    setSupMultiplier(String(item.price_multiplier));
    setSupMoq(String(item.moq_qty));
    setSupLeadTime(String(item.lead_time_hours));
    setErrorMessage(null);
    setSuccessMessage(null);
    setFormOpen(true);
  };

  const handleBranchSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMessage(null);
    setSuccessMessage(null);
    setSubmitting(true);

    const payload = {
      code: branchCode.trim(),
      name: branchName.trim(),
      location: branchLocation.trim(),
      transfer_cost_base_idr: Number(branchTransferCost) || 0,
    };
    const res = editingId
      ? await updateBranch(editingId, payload, sessionToken)
      : await createBranch(payload, sessionToken);
    setSubmitting(false);

    if (!res.ok) {
      setErrorMessage(res.message);
      return;
    }

    setSuccessMessage(editingId ? 'Cabang berhasil diperbarui.' : 'Cabang berhasil ditambahkan.');
    closeForm();
    await onMutated();
  };

  const handleIngredientSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMessage(null);
    setSuccessMessage(null);
    setSubmitting(true);

    const payload = {
      sku: ingSku.trim(),
      name: ingName.trim(),
      unit: ingUnit.trim(),
      default_shelf_life_hours: Number(ingShelfLife) || 48,
      safety_stock_qty: Number(ingSafetyStock) || 0,
      unit_cost_idr: Number(ingUnitCost) || 0,
    };
    const res = editingId
      ? await updateIngredient(editingId, payload, sessionToken)
      : await createIngredient(payload, sessionToken);
    setSubmitting(false);

    if (!res.ok) {
      setErrorMessage(res.message);
      return;
    }

    setSuccessMessage(
      editingId ? 'Bahan baku berhasil diperbarui.' : 'Bahan baku berhasil ditambahkan.',
    );
    closeForm();
    await onMutated();
  };

  const handleSupplierSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMessage(null);
    setSuccessMessage(null);
    setSubmitting(true);

    const payload = {
      name: supName.trim(),
      tier: supTier,
      ingredient_id: supIngredientId || null,
      unit_price_idr: Number(supUnitPrice) || 0,
      price_multiplier: Number(supMultiplier) || 1,
      moq_qty: Number(supMoq) || 0,
      lead_time_hours: Number(supLeadTime) || 12,
    };
    const res = editingId
      ? await updateSupplier(editingId, payload, sessionToken)
      : await createSupplier(payload, sessionToken);
    setSubmitting(false);

    if (!res.ok) {
      setErrorMessage(res.message);
      return;
    }

    setSuccessMessage(editingId ? 'Pemasok berhasil diperbarui.' : 'Pemasok berhasil ditambahkan.');
    closeForm();
    await onMutated();
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setErrorMessage(null);
    setSuccessMessage(null);
    setSubmitting(true);

    const target = deleteTarget;
    const res =
      target.entity === 'branches'
        ? await deleteBranch(target.id, sessionToken)
        : target.entity === 'ingredients'
          ? await deleteIngredient(target.id, sessionToken)
          : await deleteSupplier(target.id, sessionToken);

    setSubmitting(false);
    setDeleteTarget(null);

    if (!res.ok) {
      if (res.status === 409) {
        setConflictMessage(res.message);
      } else {
        setErrorMessage(res.message);
      }
      return;
    }

    setSuccessMessage(res.data.message);
    await onMutated();
  };

  const openCreateActive = () => {
    if (entityTab === 'branches') openCreateBranch();
    else if (entityTab === 'ingredients') openCreateIngredient();
    else openCreateSupplier();
  };

  const addButtonLabel =
    entityTab === 'branches'
      ? 'Tambah Cabang'
      : entityTab === 'ingredients'
        ? 'Tambah Bahan Baku'
        : 'Tambah Pemasok';

  return (
    <div className="space-y-5">
      {!sessionActive && (
        <div className="ledger-panel border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-700">
          Aktifkan Sesi Demo (1-Klik) di bilah atas untuk menambah, mengubah, atau menghapus Master
          Data.
        </div>
      )}

      {successMessage && (
        <div className="ledger-panel border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          {successMessage}
        </div>
      )}

      {errorMessage && (
        <div
          role="alert"
          className="ledger-panel border border-danger-200 bg-danger-50 px-4 py-3 text-sm text-danger-700"
        >
          {errorMessage}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          {ENTITY_TABS.map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => {
                setEntityTab(tab.key);
                closeForm();
              }}
              className={`ledger-focus-ring inline-flex min-h-9 cursor-pointer items-center justify-center rounded-md border px-3.5 text-xs font-semibold transition-colors ${
                entityTab === tab.key
                  ? 'border-emerald-600 bg-emerald-50 text-emerald-700'
                  : 'border-border-subtle bg-bg-card text-text-secondary hover:bg-bg-subtle'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <button
          type="button"
          onClick={openCreateActive}
          disabled={!sessionActive}
          className="ledger-focus-ring inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md bg-emerald-600 px-4 text-xs font-semibold text-white hover:bg-emerald-700 disabled:cursor-not-allowed disabled:bg-bg-inset disabled:text-text-muted"
        >
          {addButtonLabel}
        </button>
      </div>

      {formOpen && entityTab === 'branches' && (
        <form
          onSubmit={(e) => void handleBranchSubmit(e)}
          className="ledger-card grid grid-cols-1 gap-4 border border-border-strong bg-bg-card p-5 sm:grid-cols-2"
        >
          <div>
            <label htmlFor="md-branch-code" className="block text-xs font-semibold text-text-secondary">
              Kode Cabang
            </label>
            <input
              id="md-branch-code"
              type="text"
              required
              value={branchCode}
              onChange={(e) => setBranchCode(e.target.value)}
              className="ledger-focus-ring mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 text-sm"
            />
          </div>
          <div>
            <label htmlFor="md-branch-name" className="block text-xs font-semibold text-text-secondary">
              Nama Cabang
            </label>
            <input
              id="md-branch-name"
              type="text"
              required
              value={branchName}
              onChange={(e) => setBranchName(e.target.value)}
              className="ledger-focus-ring mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 text-sm"
            />
          </div>
          <div>
            <label htmlFor="md-branch-loc" className="block text-xs font-semibold text-text-secondary">
              Lokasi
            </label>
            <input
              id="md-branch-loc"
              type="text"
              required
              value={branchLocation}
              onChange={(e) => setBranchLocation(e.target.value)}
              className="ledger-focus-ring mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 text-sm"
            />
          </div>
          <div>
            <label htmlFor="md-branch-cost" className="block text-xs font-semibold text-text-secondary">
              Ongkos Transfer Dasar (IDR)
            </label>
            <input
              id="md-branch-cost"
              type="number"
              min="0"
              value={branchTransferCost}
              onChange={(e) => setBranchTransferCost(e.target.value)}
              className="ledger-focus-ring ledger-tabular mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 font-mono text-sm"
            />
          </div>
          <div className="flex flex-wrap gap-2 sm:col-span-2">
            <button
              type="submit"
              disabled={submitting}
              className="ledger-focus-ring inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md bg-emerald-600 px-4 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
            >
              {submitting ? 'Menyimpan…' : 'Simpan Cabang'}
            </button>
            <button
              type="button"
              onClick={closeForm}
              className="ledger-focus-ring inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md border border-border-strong bg-bg-card px-4 text-xs font-semibold text-text-secondary"
            >
              Batal
            </button>
          </div>
        </form>
      )}

      {formOpen && entityTab === 'ingredients' && (
        <form
          onSubmit={(e) => void handleIngredientSubmit(e)}
          className="ledger-card grid grid-cols-1 gap-4 border border-border-strong bg-bg-card p-5 sm:grid-cols-3"
        >
          <div>
            <label htmlFor="md-ing-sku" className="block text-xs font-semibold text-text-secondary">
              SKU
            </label>
            <input
              id="md-ing-sku"
              type="text"
              required
              value={ingSku}
              onChange={(e) => setIngSku(e.target.value)}
              className="ledger-focus-ring mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 text-sm"
            />
          </div>
          <div>
            <label htmlFor="md-ing-name" className="block text-xs font-semibold text-text-secondary">
              Nama Bahan
            </label>
            <input
              id="md-ing-name"
              type="text"
              required
              value={ingName}
              onChange={(e) => setIngName(e.target.value)}
              className="ledger-focus-ring mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 text-sm"
            />
          </div>
          <div>
            <label htmlFor="md-ing-unit" className="block text-xs font-semibold text-text-secondary">
              Satuan
            </label>
            <input
              id="md-ing-unit"
              type="text"
              required
              value={ingUnit}
              onChange={(e) => setIngUnit(e.target.value)}
              className="ledger-focus-ring mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 text-sm"
            />
          </div>
          <div>
            <label htmlFor="md-ing-shelf" className="block text-xs font-semibold text-text-secondary">
              Umur Simpan (jam)
            </label>
            <input
              id="md-ing-shelf"
              type="number"
              min="12"
              max="240"
              value={ingShelfLife}
              onChange={(e) => setIngShelfLife(e.target.value)}
              className="ledger-focus-ring ledger-tabular mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 font-mono text-sm"
            />
          </div>
          <div>
            <label htmlFor="md-ing-safety" className="block text-xs font-semibold text-text-secondary">
              Safety Stock
            </label>
            <input
              id="md-ing-safety"
              type="number"
              min="0"
              step="0.01"
              value={ingSafetyStock}
              onChange={(e) => setIngSafetyStock(e.target.value)}
              className="ledger-focus-ring ledger-tabular mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 font-mono text-sm"
            />
          </div>
          <div>
            <label htmlFor="md-ing-cost" className="block text-xs font-semibold text-text-secondary">
              Harga Acuan (IDR)
            </label>
            <input
              id="md-ing-cost"
              type="number"
              min="0"
              value={ingUnitCost}
              onChange={(e) => setIngUnitCost(e.target.value)}
              className="ledger-focus-ring ledger-tabular mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 font-mono text-sm"
            />
          </div>
          <div className="flex flex-wrap gap-2 sm:col-span-3">
            <button
              type="submit"
              disabled={submitting}
              className="ledger-focus-ring inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md bg-emerald-600 px-4 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
            >
              {submitting ? 'Menyimpan…' : 'Simpan Bahan Baku'}
            </button>
            <button
              type="button"
              onClick={closeForm}
              className="ledger-focus-ring inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md border border-border-strong bg-bg-card px-4 text-xs font-semibold text-text-secondary"
            >
              Batal
            </button>
          </div>
        </form>
      )}

      {formOpen && entityTab === 'suppliers' && (
        <form
          onSubmit={(e) => void handleSupplierSubmit(e)}
          className="ledger-card grid grid-cols-1 gap-4 border border-border-strong bg-bg-card p-5 sm:grid-cols-3"
        >
          <div>
            <label htmlFor="md-sup-name" className="block text-xs font-semibold text-text-secondary">
              Nama Pemasok
            </label>
            <input
              id="md-sup-name"
              type="text"
              required
              value={supName}
              onChange={(e) => setSupName(e.target.value)}
              className="ledger-focus-ring mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 text-sm"
            />
          </div>
          <div>
            <label htmlFor="md-sup-tier" className="block text-xs font-semibold text-text-secondary">
              Tier
            </label>
            <select
              id="md-sup-tier"
              value={supTier}
              onChange={(e) => setSupTier(e.target.value as SupplierTier)}
              className="ledger-focus-ring mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 text-sm"
            >
              <option value="PRIMARY">PRIMARY</option>
              <option value="BACKUP">BACKUP</option>
              <option value="EMERGENCY">EMERGENCY</option>
            </select>
          </div>
          <div>
            <label htmlFor="md-sup-ing" className="block text-xs font-semibold text-text-secondary">
              Bahan Spesifik (opsional)
            </label>
            <select
              id="md-sup-ing"
              value={supIngredientId}
              onChange={(e) => setSupIngredientId(e.target.value)}
              className="ledger-focus-ring mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 text-sm"
            >
              <option value="">Semua Bahan</option>
              {ingredients.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="md-sup-price" className="block text-xs font-semibold text-text-secondary">
              Harga Dasar (IDR)
            </label>
            <input
              id="md-sup-price"
              type="number"
              min="0"
              value={supUnitPrice}
              onChange={(e) => setSupUnitPrice(e.target.value)}
              className="ledger-focus-ring ledger-tabular mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 font-mono text-sm"
            />
          </div>
          <div>
            <label htmlFor="md-sup-mult" className="block text-xs font-semibold text-text-secondary">
              Pengali Harga
            </label>
            <input
              id="md-sup-mult"
              type="number"
              min="0.01"
              step="0.01"
              value={supMultiplier}
              onChange={(e) => setSupMultiplier(e.target.value)}
              className="ledger-focus-ring ledger-tabular mt-1 h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-3 font-mono text-sm"
            />
          </div>
          <div>
            <label htmlFor="md-sup-moq" className="block text-xs font-semibold text-text-secondary">
              MOQ / Lead Time (jam)
            </label>
            <div className="mt-1 grid grid-cols-2 gap-2">
              <input
                id="md-sup-moq"
                type="number"
                min="0"
                step="0.01"
                value={supMoq}
                onChange={(e) => setSupMoq(e.target.value)}
                aria-label="MOQ"
                className="ledger-focus-ring ledger-tabular h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-2 font-mono text-sm"
              />
              <input
                id="md-sup-lead"
                type="number"
                min="1"
                value={supLeadTime}
                onChange={(e) => setSupLeadTime(e.target.value)}
                aria-label="Lead Time"
                className="ledger-focus-ring ledger-tabular h-10 w-full rounded-md border border-border-strong bg-bg-canvas px-2 font-mono text-sm"
              />
            </div>
          </div>
          <div className="flex flex-wrap gap-2 sm:col-span-3">
            <button
              type="submit"
              disabled={submitting}
              className="ledger-focus-ring inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md bg-emerald-600 px-4 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
            >
              {submitting ? 'Menyimpan…' : 'Simpan Pemasok'}
            </button>
            <button
              type="button"
              onClick={closeForm}
              className="ledger-focus-ring inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md border border-border-strong bg-bg-card px-4 text-xs font-semibold text-text-secondary"
            >
              Batal
            </button>
          </div>
        </form>
      )}

      {entityTab === 'branches' && (
        <section className="ledger-card overflow-hidden border border-border-subtle bg-bg-card">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] border-collapse text-left text-sm">
              <thead className="bg-bg-subtle text-xs font-semibold text-text-muted">
                <tr>
                  <th className="px-5 py-3">Kode</th>
                  <th className="px-4 py-3">Nama Cabang</th>
                  <th className="px-4 py-3">Lokasi</th>
                  <th className="px-4 py-3 text-right">Ongkos Transfer</th>
                  <th className="px-5 py-3 text-right">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {branches.map((branch) => (
                  <tr key={branch.id}>
                    <td className="px-5 py-3 font-mono text-xs font-semibold">{branch.code}</td>
                    <td className="px-4 py-3 font-medium text-text-primary">{branch.name}</td>
                    <td className="px-4 py-3 text-text-secondary">{branch.location}</td>
                    <td className="ledger-tabular px-4 py-3 text-right font-mono">
                      {formatIdr(branch.transfer_cost_base_idr)}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <div className="inline-flex gap-2">
                        <button
                          type="button"
                          disabled={!sessionActive}
                          onClick={() => openEditBranch(branch)}
                          className="ledger-focus-ring cursor-pointer rounded-md border border-border-strong px-2.5 py-1 text-xs font-semibold text-text-primary disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          disabled={!sessionActive}
                          onClick={() =>
                            setDeleteTarget({
                              entity: 'branches',
                              id: branch.id,
                              label: branch.name,
                            })
                          }
                          className="ledger-focus-ring cursor-pointer rounded-md border border-danger-600 px-2.5 py-1 text-xs font-semibold text-danger-700 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          Hapus
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {entityTab === 'ingredients' && (
        <section className="ledger-card overflow-hidden border border-border-subtle bg-bg-card">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] border-collapse text-left text-sm">
              <thead className="bg-bg-subtle text-xs font-semibold text-text-muted">
                <tr>
                  <th className="px-5 py-3">SKU</th>
                  <th className="px-4 py-3">Bahan Baku</th>
                  <th className="px-4 py-3 text-right">Umur Simpan</th>
                  <th className="px-4 py-3 text-right">Safety Stock</th>
                  <th className="px-4 py-3 text-right">Harga Acuan</th>
                  <th className="px-5 py-3 text-right">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {ingredients.map((item) => (
                  <tr key={item.id}>
                    <td className="px-5 py-3 font-mono text-xs font-semibold">{item.sku}</td>
                    <td className="px-4 py-3 font-medium text-text-primary">{item.name}</td>
                    <td className="ledger-tabular px-4 py-3 text-right font-mono">
                      {item.default_shelf_life_hours} jam
                    </td>
                    <td className="ledger-tabular px-4 py-3 text-right font-mono">
                      {formatQty(item.safety_stock_qty, item.unit)}
                    </td>
                    <td className="ledger-tabular px-4 py-3 text-right font-mono">
                      {formatIdr(item.unit_cost_idr)}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <div className="inline-flex gap-2">
                        <button
                          type="button"
                          disabled={!sessionActive}
                          onClick={() => openEditIngredient(item)}
                          className="ledger-focus-ring cursor-pointer rounded-md border border-border-strong px-2.5 py-1 text-xs font-semibold text-text-primary disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          disabled={!sessionActive}
                          onClick={() =>
                            setDeleteTarget({
                              entity: 'ingredients',
                              id: item.id,
                              label: item.name,
                            })
                          }
                          className="ledger-focus-ring cursor-pointer rounded-md border border-danger-600 px-2.5 py-1 text-xs font-semibold text-danger-700 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          Hapus
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {entityTab === 'suppliers' && (
        <section className="ledger-card overflow-hidden border border-border-subtle bg-bg-card">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] border-collapse text-left text-sm">
              <thead className="bg-bg-subtle text-xs font-semibold text-text-muted">
                <tr>
                  <th className="px-5 py-3">Pemasok</th>
                  <th className="px-4 py-3">Tier</th>
                  <th className="px-4 py-3 text-right">Harga Dasar</th>
                  <th className="px-4 py-3 text-right">MOQ</th>
                  <th className="px-4 py-3 text-right">Lead Time</th>
                  <th className="px-5 py-3 text-right">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {suppliers.map((item) => (
                  <tr key={item.id}>
                    <td className="px-5 py-3 font-medium text-text-primary">{item.name}</td>
                    <td className="px-4 py-3 font-mono text-xs">{item.tier}</td>
                    <td className="ledger-tabular px-4 py-3 text-right font-mono">
                      {formatIdr(item.unit_price_idr)}
                    </td>
                    <td className="ledger-tabular px-4 py-3 text-right font-mono">
                      {formatQty(item.moq_qty)}
                    </td>
                    <td className="ledger-tabular px-4 py-3 text-right font-mono">
                      {item.lead_time_hours} jam
                    </td>
                    <td className="px-5 py-3 text-right">
                      <div className="inline-flex gap-2">
                        <button
                          type="button"
                          disabled={!sessionActive}
                          onClick={() => openEditSupplier(item)}
                          className="ledger-focus-ring cursor-pointer rounded-md border border-border-strong px-2.5 py-1 text-xs font-semibold text-text-primary disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          disabled={!sessionActive}
                          onClick={() =>
                            setDeleteTarget({
                              entity: 'suppliers',
                              id: item.id,
                              label: item.name,
                            })
                          }
                          className="ledger-focus-ring cursor-pointer rounded-md border border-danger-600 px-2.5 py-1 text-xs font-semibold text-danger-700 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          Hapus
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {deleteTarget && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-40 flex items-center justify-center bg-text-primary/40 p-4"
        >
          <div className="ledger-card w-full max-w-md border border-border-strong bg-bg-card p-6">
            <h3 className="text-lg font-bold text-text-primary">Konfirmasi Hapus Data</h3>
            <p className="mt-2 text-sm text-text-secondary">
              Yakin ingin menghapus <strong>{deleteTarget.label}</strong>? Sistem akan menolak
              penghapusan jika data masih terikat batch aktif atau riwayat.
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                className="ledger-focus-ring inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md border border-border-strong bg-bg-card px-4 text-xs font-semibold text-text-secondary"
              >
                Batal
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={() => void handleConfirmDelete()}
                className="ledger-focus-ring inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md bg-danger-600 px-4 text-xs font-semibold text-white hover:bg-danger-700 disabled:opacity-60"
              >
                {submitting ? 'Menghapus…' : 'Ya, Hapus'}
              </button>
            </div>
          </div>
        </div>
      )}

      {conflictMessage && (
        <div
          role="alertdialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-text-primary/40 p-4"
        >
          <div className="ledger-card w-full max-w-md border border-danger-600 bg-bg-card p-6">
            <h3 className="text-lg font-bold text-danger-700">Penghapusan Ditolak (409)</h3>
            <p className="mt-2 text-sm text-text-primary">{conflictMessage}</p>
            <div className="mt-5 flex justify-end">
              <button
                type="button"
                onClick={() => setConflictMessage(null)}
                className="ledger-focus-ring inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md bg-danger-600 px-4 text-xs font-semibold text-white"
              >
                Tutup
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
