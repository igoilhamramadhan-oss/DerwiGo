import { useState } from 'react';
import { Link } from 'react-router-dom';
import { formatSnapshotTimestamp } from '../../lib/format';
import type { AuditActorRole, AuditLogResponse } from '../../types/api';

export const AUDIT_ACTOR_ROLE_OPTIONS: Array<{ value: AuditActorRole; label: string }> = [
  { value: 'MANAGER', label: 'Manajer Operasional (MANAGER)' },
  { value: 'KITCHEN_HEAD', label: 'Kepala Dapur (KITCHEN_HEAD)' },
  { value: 'AI_AGENT', label: 'Agen AI (AI_AGENT)' },
  { value: 'SYSTEM', label: 'Sistem (SYSTEM)' },
];

export const AUDIT_EVENT_TYPE_LABELS: Record<string, string> = {
  HITL_APPROVED: 'Persetujuan HITL',
  HITL_MANUAL_OVERRIDE: 'Override Manual HITL',
  PREFLIGHT_STALE_BLOCKED: 'Blokir Pre-Flight Stale',
  HITL_REJECTED: 'Penolakan HITL',
  HITL_REJECT_LIMIT_REACHED: 'Batas Tolak 2x Tercapai',
  PO_DUPLICATE_PREVENTED: 'Duplikat PO Dicegah',
  TRANSFER_RECEIVED: 'Transfer Barang Diterima',
};

export const AUDIT_EVENT_TYPE_OPTIONS = Object.entries(AUDIT_EVENT_TYPE_LABELS).map(
  ([value, label]) => ({ value, label }),
);

interface AuditLogTableProps {
  logs: AuditLogResponse[];
}

function renderMetadataValue(value: unknown) {
  if (value === null || value === undefined) {
    return <span className="text-text-muted">-</span>;
  }
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
    return <span className="font-mono text-xs break-all text-text-primary">{String(value)}</span>;
  }
  return (
    <pre className="mt-1 overflow-x-auto rounded-sm border border-border-subtle bg-bg-subtle p-2 font-mono text-xs whitespace-pre-wrap break-words text-text-primary">
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

export function AuditLogTable({ logs }: AuditLogTableProps) {
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});

  const toggleExpanded = (id: string) => {
    setExpandedIds((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  if (logs.length === 0) {
    return (
      <div className="ledger-card border border-border-subtle bg-bg-card p-6 text-sm text-text-secondary">
        <p className="font-semibold text-text-primary">Belum ada catatan jejak audit.</p>
        <p className="mt-1">
          Catatan keputusan HITL, validasi Pre-Flight, dan penerimaan logistik akan terekam kronologis di sini.
        </p>
        <Link
          to="/"
          className="ledger-focus-ring mt-3 inline-flex min-h-11 items-center rounded-md border border-border-strong bg-bg-subtle px-3 text-sm font-semibold text-text-primary hover:bg-bg-inset lg:min-h-10"
        >
          Buka Layar Komando
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {logs.map((log) => {
        const isExpanded = Boolean(expandedIds[log.id]);
        const eventLabel = AUDIT_EVENT_TYPE_LABELS[log.event_type] ?? log.event_type;
        const metadataEntries = log.metadata_json ? Object.entries(log.metadata_json) : [];

        return (
          <article key={log.id} className="ledger-card border border-border-subtle bg-bg-card p-4 sm:p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 flex-1 space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs text-text-muted">
                    {formatSnapshotTimestamp(log.created_at)}
                  </span>
                  <span className="inline-flex items-center rounded-sm border border-border-strong bg-bg-subtle px-2 py-0.5 font-mono text-xs font-semibold text-text-primary">
                    {log.actor_role}
                  </span>
                  <span className="inline-flex items-center rounded-sm bg-bg-inset px-2 py-0.5 text-xs font-semibold text-text-primary">
                    {eventLabel}
                  </span>
                  {log.manual_override && (
                    <span className="badge-override inline-flex items-center rounded-sm px-2 py-0.5 text-xs font-bold">
                      MANUAL_OVERRIDE
                    </span>
                  )}
                </div>

                <p className="text-sm font-medium text-text-primary">{log.summary}</p>
              </div>

              <button
                type="button"
                aria-expanded={isExpanded}
                onClick={() => toggleExpanded(log.id)}
                className="ledger-focus-ring inline-flex min-h-11 shrink-0 cursor-pointer items-center justify-center rounded-md border border-border-strong bg-bg-subtle px-3 text-xs font-semibold text-text-primary hover:bg-bg-inset lg:min-h-10"
              >
                {isExpanded ? 'Tutup Detail' : 'Lihat Detail'}
              </button>
            </div>

            {isExpanded && (
              <dl className="mt-4 divide-y divide-border-subtle border-t border-border-subtle pt-3 text-xs">
                <div className="grid grid-cols-1 gap-1 py-2 sm:grid-cols-3 sm:gap-4">
                  <dt className="font-semibold text-text-secondary">Audit ID</dt>
                  <dd className="font-mono break-all text-text-primary sm:col-span-2">{log.id}</dd>
                </div>

                <div className="grid grid-cols-1 gap-1 py-2 sm:grid-cols-3 sm:gap-4">
                  <dt className="font-semibold text-text-secondary">Snapshot Timestamp</dt>
                  <dd className="font-mono break-all text-text-primary sm:col-span-2">
                    {log.snapshot_timestamp ? formatSnapshotTimestamp(log.snapshot_timestamp) : '-'}
                  </dd>
                </div>

                <div className="grid grid-cols-1 gap-1 py-2 sm:grid-cols-3 sm:gap-4">
                  <dt className="font-semibold text-text-secondary">Idempotency Key</dt>
                  <dd className="font-mono break-all text-text-primary sm:col-span-2">
                    {log.idempotency_key ?? '-'}
                  </dd>
                </div>

                {log.reject_reason && (
                  <div className="grid grid-cols-1 gap-1 py-2 sm:grid-cols-3 sm:gap-4">
                    <dt className="font-semibold text-text-secondary">Alasan Penolakan</dt>
                    <dd className="text-text-primary sm:col-span-2">{log.reject_reason}</dd>
                  </div>
                )}

                {metadataEntries.map(([key, value]) => (
                  <div key={key} className="grid grid-cols-1 gap-1 py-2 sm:grid-cols-3 sm:gap-4">
                    <dt className="font-mono font-semibold text-text-secondary">{key}</dt>
                    <dd className="sm:col-span-2">{renderMetadataValue(value)}</dd>
                  </div>
                ))}
              </dl>
            )}
          </article>
        );
      })}
    </div>
  );
}
