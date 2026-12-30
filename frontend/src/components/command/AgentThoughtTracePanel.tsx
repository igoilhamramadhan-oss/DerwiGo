import type {
  AgentRunMode,
  AgentToolName,
  AgentTraceEvent,
  AgentTraceStatus,
} from '../../types/api';

interface AgentStepDefinition {
  stepIndex: number;
  toolName: AgentToolName;
  label: string;
  idleHint: string;
}

export const AGENT_STEPS: readonly AgentStepDefinition[] = [
  {
    stepIndex: 1,
    toolName: 'audit_inventory_and_pos',
    label: 'Audit Stok & Penjualan',
    idleHint: 'Menunggu pemicu skenario.',
  },
  {
    stepIndex: 2,
    toolName: 'evaluate_internal_transfer',
    label: 'Evaluasi Transfer FEFO',
    idleHint: 'Menunggu hasil audit stok.',
  },
  {
    stepIndex: 3,
    toolName: 'compare_supplier_catalog',
    label: 'Bandingkan Katalog Pemasok',
    idleHint: 'Menunggu evaluasi transfer.',
  },
  {
    stepIndex: 4,
    toolName: 'calculate_shelf_life_procurement',
    label: 'Hitung Pengadaan & MOQ',
    idleHint: 'Menunggu katalog pemasok.',
  },
  {
    stepIndex: 5,
    toolName: 'stage_operational_drafts',
    label: 'Susun Draf Keputusan HITL',
    idleHint: 'Menunggu kalkulasi PO selesai.',
  },
];

const STEP_STATUS_STYLE: Record<
  AgentTraceStatus | 'IDLE',
  { label: string; badgeClass: string; rowClass: string }
> = {
  IDLE: {
    label: 'Menunggu',
    badgeClass: 'border-border-subtle bg-bg-card text-text-secondary',
    rowClass: 'border-border-subtle bg-bg-subtle',
  },
  RUNNING: {
    label: 'Berjalan',
    badgeClass: 'badge-transit',
    rowClass: 'border-info-200 bg-info-50',
  },
  COMPLETED: {
    label: 'Selesai',
    badgeClass: 'badge-safe',
    rowClass: 'border-border-subtle bg-bg-subtle',
  },
  REPLAYED: {
    label: 'Replay',
    badgeClass: 'badge-replay',
    rowClass: 'border-info-200 bg-bg-subtle',
  },
  INTERRUPTED_HITL: {
    label: 'Jeda HITL',
    badgeClass: 'badge-pending',
    rowClass: 'border-amber-200 bg-amber-50',
  },
  FAILED: {
    label: 'Gagal',
    badgeClass: 'badge-override',
    rowClass: 'border-danger-200 bg-danger-50',
  },
};

function formatTraceTime(isoTimestamp: string): string {
  const parsed = new Date(isoTimestamp);
  if (Number.isNaN(parsed.getTime())) {
    return isoTimestamp;
  }
  return parsed.toLocaleTimeString('id-ID', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

interface AgentThoughtTracePanelProps {
  runMode: AgentRunMode | null;
  replayActive: boolean;
  isStreaming: boolean;
  stepsByIndex: Partial<Record<number, AgentTraceEvent>>;
  streamError: string | null;
}

export function AgentThoughtTracePanel({
  runMode,
  replayActive,
  isStreaming,
  stepsByIndex,
  streamError,
}: AgentThoughtTracePanelProps) {
  const hasAnyEvent = Object.keys(stepsByIndex).length > 0;
  const showReplayBadge = replayActive || runMode === 'REPLAY_MODE';

  return (
    <section
      aria-labelledby="trace-panel-heading"
      aria-live="polite"
      className="ledger-card border border-border-subtle bg-bg-card p-5"
    >
      <div className="flex items-center justify-between gap-2">
        <h2
          id="trace-panel-heading"
          className="text-base font-bold text-text-primary"
          style={{ fontFamily: 'var(--font-display)' }}
        >
          Jejak Penalaran Agen AI
        </h2>

        {showReplayBadge ? (
          <span className="badge-replay inline-flex shrink-0 items-center rounded-sm border px-2 py-0.5 font-mono text-xs font-semibold">
            REPLAY_MODE
          </span>
        ) : runMode === 'LIVE_GEMINI' || isStreaming ? (
          <span className="badge-transit inline-flex shrink-0 items-center rounded-sm border px-2 py-0.5 font-mono text-xs font-semibold">
            LIVE_GEMINI
          </span>
        ) : (
          <span className="inline-flex shrink-0 items-center rounded-sm border border-border-subtle bg-bg-subtle px-2 py-0.5 font-mono text-xs font-semibold text-text-secondary">
            SIAGA
          </span>
        )}
      </div>

      {!hasAnyEvent && !isStreaming && !streamError && (
        <p className="mt-2 text-xs text-text-secondary">
          Pilih salah satu skenario What-If di atas untuk menyaksikan 5 langkah penalaran agen AI
          secara langsung.
        </p>
      )}

      {streamError && (
        <div
          role="alert"
          className="mt-3 rounded-md border border-danger-200 bg-danger-50 px-3 py-2.5 text-xs font-medium text-danger-700"
        >
          {streamError}
        </div>
      )}

      <ol className="mt-3.5 space-y-2">
        {AGENT_STEPS.map((slot) => {
          const event = stepsByIndex[slot.stepIndex];
          const statusKey: AgentTraceStatus | 'IDLE' = event ? event.status : 'IDLE';
          const visual = STEP_STATUS_STYLE[statusKey] ?? STEP_STATUS_STYLE.IDLE;

          return (
            <li
              key={slot.stepIndex}
              className={`rounded-md border px-3 py-2.5 transition-colors ${visual.rowClass}`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="min-w-0 truncate text-xs font-semibold text-text-primary">
                  {slot.stepIndex}. {slot.label}
                </span>
                <span
                  className={`${visual.badgeClass} inline-flex shrink-0 items-center rounded-sm border px-2 py-0.5 font-mono text-[11px] font-semibold`}
                >
                  {visual.label}
                </span>
              </div>

              <p className="mt-1 text-xs leading-relaxed text-text-secondary">
                {event ? event.summary : slot.idleHint}
              </p>

              <div className="mt-1.5 flex items-center justify-between gap-2 font-mono text-[11px] text-text-muted">
                <span className="min-w-0 truncate">{event ? event.tool_name : slot.toolName}</span>
                {event && (
                  <span className="ledger-tabular shrink-0">{formatTraceTime(event.timestamp)}</span>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
