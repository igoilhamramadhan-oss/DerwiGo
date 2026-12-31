import { useCallback, useEffect, useRef, useState } from 'react';

import {
  AUDIT_ACTOR_ROLE_OPTIONS,
  AUDIT_EVENT_TYPE_OPTIONS,
  AuditLogTable,
} from '../components/audit/AuditLogTable';
import { fetchAuditLogs } from '../lib/api';
import type { AuditActorRole, AuditLogResponse } from '../types/api';

export function AuditLogsPage() {
  const [logs, setLogs] = useState<AuditLogResponse[]>([]);
  const [actorRoleFilter, setActorRoleFilter] = useState<AuditActorRole | ''>('');
  const [eventTypeFilter, setEventTypeFilter] = useState<string>('');
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const requestSeqRef = useRef(0);
  const isMountedRef = useRef(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  const loadAuditLogs = useCallback(async () => {
    const reqId = ++requestSeqRef.current;
    setIsLoading(true);
    setLoadError(null);

    const res = await fetchAuditLogs({
      actorRole: actorRoleFilter || null,
      eventType: eventTypeFilter || null,
    });

    if (!isMountedRef.current || reqId !== requestSeqRef.current) {
      return;
    }

    if (!res.ok) {
      setLoadError(res.message);
      setIsLoading(false);
      return;
    }

    setLogs(res.data);
    setIsLoading(false);
  }, [actorRoleFilter, eventTypeFilter]);

  useEffect(() => {
    void loadAuditLogs();
  }, [loadAuditLogs]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border-subtle pb-4">
        <div>
          <h1
            className="text-2xl font-extrabold tracking-tight text-text-primary sm:text-[28px]"
            style={{ fontFamily: 'var(--font-display)' }}
          >
            Jejak Audit &amp; Keputusan Agen
          </h1>
          <p className="mt-1 text-sm text-text-secondary sm:text-base">
            Catatan kronologis otorisasi HITL, validasi Pre-Flight 12 jam, dan kunci idempotensi PO
            pemasok.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadAuditLogs()}
          disabled={isLoading}
          className="ledger-focus-ring inline-flex min-h-11 cursor-pointer items-center justify-center rounded-md border border-border-strong bg-bg-card px-4 text-sm font-semibold text-text-primary transition-colors hover:bg-bg-subtle disabled:cursor-not-allowed disabled:bg-bg-inset disabled:text-text-muted lg:min-h-10"
        >
          Segarkan Jejak Audit
        </button>
      </div>

      <section className="ledger-panel grid grid-cols-1 gap-4 border border-border-subtle bg-bg-card p-4 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="audit-actor-filter" className="block text-xs font-semibold text-text-secondary">
            Peran Aktor
          </label>
          <select
            id="audit-actor-filter"
            aria-label="Filter Peran Aktor"
            value={actorRoleFilter}
            onChange={(e) => setActorRoleFilter(e.target.value as AuditActorRole | '')}
            className="ledger-focus-ring h-11 w-full rounded-md border border-border-strong bg-bg-subtle px-3 text-sm font-medium text-text-primary lg:h-10"
          >
            <option value="">Semua Peran</option>
            {AUDIT_ACTOR_ROLE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div className="space-y-1">
          <label htmlFor="audit-event-filter" className="block text-xs font-semibold text-text-secondary">
            Jenis Peristiwa
          </label>
          <select
            id="audit-event-filter"
            aria-label="Filter Jenis Peristiwa"
            value={eventTypeFilter}
            onChange={(e) => setEventTypeFilter(e.target.value)}
            className="ledger-focus-ring h-11 w-full rounded-md border border-border-strong bg-bg-subtle px-3 text-sm font-medium text-text-primary lg:h-10"
          >
            <option value="">Semua Peristiwa</option>
            {AUDIT_EVENT_TYPE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </section>

      {loadError ? (
        <div
          role="alert"
          className="ledger-panel flex flex-wrap items-center justify-between gap-3 border border-danger-200 bg-danger-50 p-4 text-sm text-danger-700"
        >
          <span>{loadError}</span>
          <button
            type="button"
            disabled={isLoading}
            onClick={() => void loadAuditLogs()}
            className="ledger-focus-ring inline-flex min-h-11 cursor-pointer items-center justify-center rounded-md border border-danger-700 bg-bg-card px-4 text-sm font-semibold text-danger-700 hover:bg-danger-50 disabled:cursor-not-allowed disabled:opacity-60 lg:min-h-10"
          >
            Coba Lagi
          </button>
        </div>
      ) : isLoading ? (
        <div className="space-y-3" aria-busy="true" aria-label="Memuat jejak audit">
          <div className="h-24 animate-pulse rounded-md bg-bg-inset" />
          <div className="h-24 animate-pulse rounded-md bg-bg-inset" />
        </div>
      ) : (
        <AuditLogTable logs={logs} />
      )}
    </div>
  );
}
