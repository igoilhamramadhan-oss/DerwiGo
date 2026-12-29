import { formatTimestampShort } from '../lib/format';
import type { AgentToolName, AgentTraceEvent } from '../types/api';
import StatusBadge from './StatusBadge';

const TOOL_STEPS: { name: AgentToolName; label: string }[] = [
  { name: 'audit_inventory_and_pos', label: '1. Audit Stok & Burn Rate POS' },
  { name: 'evaluate_internal_transfer', label: '2. Evaluasi Transfer FEFO Internal' },
  { name: 'compare_supplier_catalog', label: '3. Bandingkan Katalog Pemasok' },
  { name: 'calculate_shelf_life_procurement', label: '4. Hitung Umur Simpan vs MOQ' },
  { name: 'stage_operational_drafts', label: '5. Siapkan Draf Jeda HITL' },
];

export interface AgentThoughtTraceProps {
  events: AgentTraceEvent[];
  isStreaming: boolean;
  errorMessage: string | null;
  onRetry: (() => void) | null;
}

export default function AgentThoughtTrace({
  events,
  isStreaming,
  errorMessage,
  onRetry,
}: AgentThoughtTraceProps) {
  const eventByTool = new Map(events.map((event) => [event.tool_name, event]));
  const isReplay = events.some((event) => event.replay_mode === true);

  return (
    <section
      aria-label="Agent Thought Trace"
      aria-live="polite"
      className="ledger-card border border-border-subtle bg-bg-subtle p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border-subtle pb-3">
        <div>
          <h2
            className="text-lg font-bold text-text-primary"
            style={{ fontFamily: 'var(--font-display)' }}
          >
            Agent Thought Trace
          </h2>
          <p className="mt-0.5 text-xs text-text-secondary">
            {isStreaming
              ? 'Menerima aliran penalaran 5 langkah dari server...'
              : 'Lima tahap kalkulasi berurutan sebelum berhenti di gerbang HITL.'}
          </p>
        </div>
        {isReplay && <StatusBadge status="REPLAY_MODE" />}
      </div>

      {errorMessage && (
        <div
          role="alert"
          className="ledger-panel mt-3 flex flex-wrap items-center justify-between gap-3 border border-danger-200 bg-danger-50 px-3 py-2.5 text-xs text-danger-700"
        >
          <span className="font-medium">{errorMessage}</span>
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="ledger-btn ledger-focus-ring cursor-pointer border border-danger-200 bg-bg-card px-3 text-xs font-semibold text-danger-700 transition-colors hover:bg-danger-100"
            >
              Coba Lagi
            </button>
          )}
        </div>
      )}

      <ol className="mt-4 space-y-2.5">
        {TOOL_STEPS.map((step) => {
          const event = eventByTool.get(step.name);
          const status = event?.status ?? (isStreaming ? 'RUNNING' : 'WAITING');

          const indicatorClass =
            status === 'INTERRUPTED_HITL'
              ? 'border-amber-200 bg-amber-50 text-amber-700'
              : status === 'FAILED'
                ? 'border-danger-200 bg-danger-50 text-danger-700'
                : status === 'COMPLETED' || status === 'REPLAYED'
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                  : status === 'RUNNING'
                    ? 'border-info-200 bg-info-50 text-info-700'
                    : 'border-border-subtle bg-bg-inset text-text-muted';

          const statusLabel =
            status === 'WAITING'
              ? 'Menunggu'
              : status === 'INTERRUPTED_HITL'
                ? 'Jeda HITL'
                : status === 'COMPLETED'
                  ? 'Selesai'
                  : status === 'REPLAYED'
                    ? 'Replay'
                    : status === 'FAILED'
                      ? 'Gagal'
                      : 'Berjalan';

          return (
            <li
              key={step.name}
              className="ledger-panel border border-border-subtle bg-bg-card px-3.5 py-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-sm font-semibold text-text-primary">
                  {step.label}
                </span>
                <span
                  className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-semibold ${indicatorClass}`}
                >
                  {statusLabel}
                </span>
              </div>
              <p className="mt-1 text-xs leading-relaxed text-text-secondary">
                {event ? event.summary : 'Menunggu pemicu simulasi.'}
              </p>
              {event && (
                <p className="ledger-mono-num mt-1.5 text-xs text-text-muted">
                  {event.tool_name} · {formatTimestampShort(event.timestamp)}
                </p>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
