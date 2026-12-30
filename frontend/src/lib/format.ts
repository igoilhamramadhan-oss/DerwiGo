const IDR_FORMATTER = new Intl.NumberFormat('id-ID', {
  style: 'currency',
  currency: 'IDR',
  maximumFractionDigits: 0,
});

const QTY_FORMATTER = new Intl.NumberFormat('id-ID', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export function formatIdr(amount: number | undefined | null): string {
  return IDR_FORMATTER.format(amount ?? 0).replace(/\u00A0/g, ' ');
}

export function formatQty(qty: number | undefined | null, unit?: string): string {
  const formatted = QTY_FORMATTER.format(qty ?? 0);
  return unit ? `${formatted} ${unit}` : formatted;
}

export function formatTimestampShort(iso: string | undefined | null): string {
  if (!iso) {
    return '-';
  }
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) {
    return iso;
  }
  return parsed.toLocaleTimeString('id-ID', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

export function formatSnapshotTimestamp(iso: string | undefined | null): string {
  if (!iso) {
    return '-';
  }
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) {
    return iso;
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
