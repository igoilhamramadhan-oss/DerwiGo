import type { BranchSummary, Ingredient, Supplier } from '../types/api';

const IDR_FORMATTER = new Intl.NumberFormat('id-ID', {
  style: 'currency',
  currency: 'IDR',
  maximumFractionDigits: 0,
});

const NUMBER_FORMATTER = new Intl.NumberFormat('id-ID', {
  maximumFractionDigits: 2,
});

export interface ReferenceMaps {
  branches: Map<string, BranchSummary>;
  ingredients: Map<string, Ingredient>;
  suppliers: Map<string, Supplier>;
}

/** Format rupiah amounts consistently with Warm Culinary Ledger tabular typography. */
export function formatIdr(amount: number | undefined | null): string {
  return IDR_FORMATTER.format(amount ?? 0);
}

/** Format stock quantities with Indonesian decimal separators. */
export function formatQty(qty: number | undefined | null, unit?: string): string {
  const formatted = NUMBER_FORMATTER.format(qty ?? 0);
  return unit ? `${formatted} ${unit}` : formatted;
}

/** Format ISO timestamps into compact local HH:mm:ss WIB-style display. */
export function formatTimestampShort(iso: string | undefined | null): string {
  if (!iso) return '-';
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleTimeString('id-ID', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

/** Build fast O(1) lookup maps so HitlDraft ID slugs render as human-readable names. */
export function createReferenceMaps(
  branches: BranchSummary[],
  ingredients: Ingredient[],
  suppliers: Supplier[],
): ReferenceMaps {
  return {
    branches: new Map(branches.map((branch) => [branch.id, branch])),
    ingredients: new Map(ingredients.map((item) => [item.id, item])),
    suppliers: new Map(suppliers.map((supplier) => [supplier.id, supplier])),
  };
}
