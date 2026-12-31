import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';

import { BatchFefoTable } from '../components/inventory/BatchFefoTable';
import { MasterDataPanel } from '../components/inventory/MasterDataPanel';
import { PosManualPanel } from '../components/inventory/PosManualPanel';
import { SupplierCatalogTable } from '../components/inventory/SupplierCatalogTable';
import { useDemoSession } from '../context/DemoSessionContext';
import {
  fetchBatches,
  fetchIngredients,
  fetchMockSupplierCatalog,
  fetchSalesLogs,
  fetchSuppliers,
} from '../lib/api';
import type {
  IngredientResponse,
  InventoryBatchResponse,
  SalesLogItem,
  SupplierCatalogItem,
  SupplierResponse,
} from '../types/api';

type InventoryTab = 'batches' | 'pos' | 'suppliers' | 'master';

export function InventoryPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { demoStatus, sessionToken, branches, retryBranches } = useDemoSession();

  const [activeTab, setActiveTab] = useState<InventoryTab>('batches');
  const [selectedIngredientId, setSelectedIngredientId] = useState<string>('');

  const [loading, setLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [batches, setBatches] = useState<InventoryBatchResponse[]>([]);
  const [salesLogs, setSalesLogs] = useState<SalesLogItem[]>([]);
  const [catalog, setCatalog] = useState<SupplierCatalogItem[]>([]);
  const [suppliers, setSuppliers] = useState<SupplierResponse[]>([]);
  const [ingredients, setIngredients] = useState<IngredientResponse[]>([]);

  const selectedBranchId = searchParams.get('branch_id') ?? '';

  const loadInventoryData = useCallback(async () => {
    setLoading(true);
    setErrorMessage(null);

    const [batchesRes, salesRes, catalogRes, ingredientsRes, suppliersRes] = await Promise.all([
      fetchBatches({
        branchId: selectedBranchId || null,
        ingredientId: selectedIngredientId || null,
      }),
      fetchSalesLogs({
        branchId: selectedBranchId || null,
        ingredientId: selectedIngredientId || null,
      }),
      fetchMockSupplierCatalog(selectedIngredientId || null),
      fetchIngredients(),
      fetchSuppliers(),
    ]);

    if (!batchesRes.ok) {
      setErrorMessage(batchesRes.message);
      setLoading(false);
      return;
    }
    if (!salesRes.ok) {
      setErrorMessage(salesRes.message);
      setLoading(false);
      return;
    }
    if (!catalogRes.ok) {
      setErrorMessage(catalogRes.message);
      setLoading(false);
      return;
    }
    if (!ingredientsRes.ok) {
      setErrorMessage(ingredientsRes.message);
      setLoading(false);
      return;
    }
    if (!suppliersRes.ok) {
      setErrorMessage(suppliersRes.message);
      setLoading(false);
      return;
    }

    setBatches(batchesRes.data);
    setSalesLogs(salesRes.data);
    setCatalog(catalogRes.data);
    setIngredients(ingredientsRes.data);
    setSuppliers(suppliersRes.data);
    setLoading(false);
  }, [selectedBranchId, selectedIngredientId]);

  useEffect(() => {
    void loadInventoryData();
  }, [loadInventoryData]);

  const handleBranchChange = (nextBranchId: string) => {
    const nextParams = new URLSearchParams(searchParams);
    if (nextBranchId) {
      nextParams.set('branch_id', nextBranchId);
    } else {
      nextParams.delete('branch_id');
    }
    setSearchParams(nextParams, { replace: true });
  };

  const handleSaleSuccess = async () => {
    await Promise.all([loadInventoryData(), retryBranches()]);
  };

  const handleOpenMasterData = () => {
    setActiveTab('master');
  };

  const tabs: { key: InventoryTab; label: string }[] = [
    { key: 'batches', label: 'Batch FEFO' },
    { key: 'pos', label: 'POS Manual & Riwayat' },
    { key: 'suppliers', label: 'Katalog Pemasok' },
    { key: 'master', label: 'Master Data' },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border-subtle pb-4">
        <div>
          <h1
            className="text-2xl font-extrabold tracking-tight text-text-primary sm:text-[28px]"
            style={{ fontFamily: 'var(--font-display)' }}
          >
            Inventaris Batch &amp; Katalog Pemasok
          </h1>
          <p className="mt-1 text-sm text-text-secondary sm:text-base">
            Pantau urutan kedaluwarsa batch (FEFO), catat simulasi penjualan POS manual, dan
            bandingkan harga efektif pemasok.
          </p>
        </div>

        <button
          type="button"
          onClick={handleOpenMasterData}
          disabled={!demoStatus.session_active}
          className="ledger-focus-ring inline-flex min-h-11 cursor-pointer items-center justify-center rounded-md bg-emerald-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:bg-bg-inset disabled:text-text-muted lg:min-h-10"
        >
          Tambah Data Master
        </button>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-4">
        <div role="tablist" aria-label="Menu Inventaris" className="flex flex-wrap gap-2">
          {tabs.map((tab) => {
            const isActive = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={isActive}
                onClick={() => setActiveTab(tab.key)}
                className={`ledger-focus-ring inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md border px-4 text-sm font-semibold transition-colors ${
                  isActive
                    ? 'border-emerald-600 bg-emerald-600 text-white'
                    : 'border-border-subtle bg-bg-card text-text-secondary hover:bg-bg-subtle hover:text-text-primary'
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2">
            <label htmlFor="inv-branch-filter" className="text-xs font-semibold text-text-secondary">
              Cabang:
            </label>
            <select
              id="inv-branch-filter"
              value={selectedBranchId}
              onChange={(e) => handleBranchChange(e.target.value)}
              className="ledger-focus-ring h-10 rounded-md border border-border-strong bg-bg-card px-3 text-sm text-text-primary"
            >
              <option value="">Semua Cabang</option>
              {branches.map((branch) => (
                <option key={branch.id} value={branch.id}>
                  {branch.code} — {branch.name}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-2">
            <label
              htmlFor="inv-ingredient-filter"
              className="text-xs font-semibold text-text-secondary"
            >
              Bahan Baku:
            </label>
            <select
              id="inv-ingredient-filter"
              value={selectedIngredientId}
              onChange={(e) => setSelectedIngredientId(e.target.value)}
              className="ledger-focus-ring h-10 rounded-md border border-border-strong bg-bg-card px-3 text-sm text-text-primary"
            >
              <option value="">Semua Bahan</option>
              {ingredients.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {loading && (
        <div className="ledger-card space-y-3 border border-border-subtle bg-bg-card p-6" aria-busy="true">
          <p className="text-sm text-text-secondary">Memuat data inventaris…</p>
          <div className="h-10 rounded-md bg-bg-inset" />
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
            onClick={() => void loadInventoryData()}
            className="ledger-focus-ring mt-3 inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md border border-danger-600 bg-bg-card px-4 text-xs font-semibold text-danger-700"
          >
            Coba Lagi
          </button>
        </div>
      )}

      {!loading && !errorMessage && activeTab === 'batches' && (
        <BatchFefoTable batches={batches} />
      )}

      {!loading && !errorMessage && activeTab === 'pos' && (
        <PosManualPanel
          branches={branches}
          ingredients={ingredients}
          salesLogs={salesLogs}
          defaultBranchId={selectedBranchId}
          defaultIngredientId={selectedIngredientId}
          sessionActive={demoStatus.session_active}
          sessionToken={sessionToken}
          onSaleSuccess={handleSaleSuccess}
          onJumpToBatches={() => setActiveTab('batches')}
        />
      )}

      {!loading && !errorMessage && activeTab === 'suppliers' && (
        <SupplierCatalogTable catalog={catalog} />
      )}

      {!loading && !errorMessage && activeTab === 'master' && (
        <MasterDataPanel
          branches={branches}
          ingredients={ingredients}
          suppliers={suppliers}
          sessionActive={demoStatus.session_active}
          sessionToken={sessionToken}
          onMutated={handleSaleSuccess}
        />
      )}
    </div>
  );
}
