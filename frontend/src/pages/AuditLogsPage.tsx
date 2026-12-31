import { useCallback, useEffect, useRef, useState } from 'react';

import { fetchAuditLogs } from '../lib/api';
import { formatSnapshotTimestamp } from '../lib/format';
import type { AuditActorRole, AuditLogResponse } from '../types/api';

const ROLE_OPTIONS: { value: AuditActorRole | ''; label: string }[] = [
  { value: '', label: 'Semua Peran' },
  { value: 'MANAGER', label: 'Manajer Operasional' },
  { value: 'KITCHEN_HEAD', label: 'Kepala Dapur Cabang' },
  { value: 'AGENT', label: 'Agen AI' },
];

const EVENT_TYPE_OPTIONS: { value: string; label: string }[] = [
  { value: '', label: 'Semua Event' },
  { value: 'HITL_APPROVED', label: 'Persetujuan HITL' },
  { value: 'HITL_MANUAL_OVERRIDE', label: 'Override Manual HITL' },
  { value: 'PREFLIGHT_STALE_BLOCKED', label: 'Blokir Pre-Flight Stale' },
  { value: 'HITL_REJECTED', label: 'Penolakan HITL' },
  { value: 'HITL_REJECT_LIMIT_REACHED', label: 'Batas Tolak 2x Tercapai' },
  { value: 'PO_DUPLICATE_PREVENTED', label: 'Duplikat PO Dicegah' },
  { value: 'TRANSFER_RECEIVED', label: 'Transfer Barang Diterima' },
];

export function AuditLogsPage() {
  const [actorRole, setActorRole] = useState<AuditActorRole | ''>('');
  const [eventType, setEventType] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [logs, setLogs] = useState<AuditLogResponse[]>([]);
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
    setLoading(true);
    setErrorMessage(null);

    const result = await fetchAuditLogs({
      actorRole,
      eventType,
      limit: 100,
    });

    if (!isMountedRef.current || reqId !== requestSeqRef.current) {
      return;
    }

    if (!result.ok) {
      setErrorMessage(result.message);
      setLoading(false);
      return;
    }

    setLogs(result.data);
    setLoading(false);
  }, [actorRole, eventType]);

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
            Catatan kronologis permanen (append-only) otorisasi HITL, penerimaan transfer FEFO, dan
            kunci idempotensi PO pemasok.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadAuditLogs()}
          disabled={loading}
          className="ledger-focus-ring inline-flex min-h-11 cursor-pointer items-center justify-center rounded-md border border-border-strong bg-bg-card px-4 text-sm font-semibold text-text-primary transition-colors hover:bg-bg-subtle disabled:cursor-not-allowed disabled:opacity-60 lg:min-h-10"
        >
          Segarkan Jejak Audit
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-4">
        <div className="flex items-center gap-2">
          <label htmlFor="audit-role-filter" className="text-xs font-semibold text-text-secondary">
            Filter Peran:
          </label>
          <select
            id="audit-role-filter"
            value={actorRole}
            onChange={(e) => setActorRole(e.target.value as AuditActorRole | '')}
            className="ledger-focus-ring h-10 rounded-md border border-border-strong bg-bg-card px-3 text-sm text-text-primary"
          >
            {ROLE_OPTIONS.map((opt) => (
              <option key={opt.label} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="audit-event-filter" className="text-xs font-semibold text-text-secondary">
            Tipe Event:
          </label>
          <select
            id="audit-event-filter"
            value={eventType}
            onChange={(e) => setEventType(e.target.value)}
            className="ledger-focus-ring h-10 rounded-md border border-border-strong bg-bg-card px-3 text-sm text-text-primary"
          >
            {EVENT_TYPE_OPTIONS.map((opt) => (
              <option key={opt.label} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {loading && (
        <div
          className="ledger-card space-y-3 border border-border-subtle bg-bg-card p-6"
          aria-busy="true"
        >
          <p className="text-sm text-text-secondary">Memuat jejak audit…</p>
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
            onClick={() => void loadAuditLogs()}
            className="ledger-focus-ring mt-3 inline-flex min-h-10 cursor-pointer items-center justify-center rounded-md border border-danger-600 bg-bg-card px-4 text-xs font-semibold text-danger-700"
          >
            Coba Lagi
          </button>
        </div>
      )}

      {!loading && !errorMessage && logs.length === 0 && (
        <div className="ledger-panel border border-border-subtle bg-bg-subtle p-6 text-center text-sm text-text-secondary">
          Belum ada catatan audit untuk filter peran atau tipe event yang dipilih.
        </div>
      )}

      {!loading && !errorMessage && logs.length > 0 && (
        <section className="ledger-card overflow-hidden border border-border-subtle bg-bg-card">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] border-collapse text-left text-sm">
              <thead className="bg-bg-subtle text-xs font-semibold text-text-muted">
                <tr>
                  <th className="px-5 py-3">Waktu</th>
                  <th className="px-4 py-3">Peran</th>
                  <th className="px-4 py-3">Tipe Event</th>
                  <th className="px-4 py-3">Ringkasan</th>
                  <th className="px-4 py-3">Flag</th>
                  <th className="px-5 py-3">Idempotency Key</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {logs.map((log) => (
                  <tr key={log.id} className="hover:bg-bg-subtle/60">
                    <td className="ledger-tabular px-5 py-3 text-xs text-text-muted">
                      {formatSnapshotTimestamp(log.created_at)}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs font-semibold text-text-primary">
                      {log.actor_role}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-text-secondary">
                      {log.event_type}
                    </td>
                    <td className="px-4 py-3 text-text-primary">
                      <p>{log.summary}</p>
                      {log.reject_reason && (
                        <p className="mt-1 text-xs text-text-secondary">
                          Alasan: {log.reject_reason}
                        </p>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {log.manual_override ? (
                        <span className="badge-override inline-flex items-center rounded-sm border px-2 py-0.5 font-mono text-xs font-semibold">
                          MANUAL_OVERRIDE
                        </span>
                      ) : (
                        <span className="text-xs text-text-muted">-</span>
                      )}
                    </td>
                    <td className="px-5 py-3 font-mono text-xs text-text-muted">
                      {log.idempotency_key ?? '-'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
