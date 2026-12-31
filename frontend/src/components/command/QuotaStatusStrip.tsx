import { getReplayReasonCopy } from '../../lib/quota';
import type { DemoStatusResponse } from '../../types/api';

interface QuotaStatusStripProps {
  demoStatus: DemoStatusResponse;
  isStatusLoading: boolean;
  cooldownRemainingSeconds: number;
}

export function QuotaStatusStrip({
  demoStatus,
  isStatusLoading,
  cooldownRemainingSeconds,
}: QuotaStatusStripProps) {
  const replayCopy = demoStatus.replay_mode
    ? getReplayReasonCopy(demoStatus.replay_reason)
    : null;

  return (
    <div className="mt-3 space-y-2 border-y border-border-subtle py-2.5">
      {isStatusLoading ? (
        <p className="min-h-6 text-xs font-medium text-text-muted">Memuat status kuota...</p>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="ledger-tabular font-mono text-xs font-semibold text-text-primary">
            Sesi {demoStatus.session_runs_used}/{demoStatus.session_runs_limit}
            <span className="mx-2 text-border-strong">|</span>
            Harian {demoStatus.daily_runs_used}/{demoStatus.daily_runs_limit} WIB
          </p>

          {demoStatus.replay_mode ? (
            <span className="badge-replay inline-flex shrink-0 items-center rounded-sm border px-2 py-0.5 font-mono text-[11px] font-semibold">
              REPLAY_MODE
            </span>
          ) : (
            <span className="badge-safe inline-flex shrink-0 items-center rounded-sm border px-2 py-0.5 text-[11px] font-semibold">
              AI Langsung
            </span>
          )}
        </div>
      )}

      {cooldownRemainingSeconds > 0 && (
        <p
          aria-live="polite"
          className="ledger-tabular rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-[11px] font-semibold text-amber-700"
        >
          Siap picu lagi dalam {cooldownRemainingSeconds} dtk · Approve, Edit, Reset, &amp; Retry
          tetap aktif.
        </p>
      )}

      {replayCopy && (
        <div
          aria-live="polite"
          className="space-y-0.5 rounded-md border border-info-200 bg-info-50 px-3 py-2 text-info-700"
        >
          <p
            className="text-xs font-bold"
            style={{ fontFamily: 'var(--font-display)' }}
          >
            {replayCopy.title}
          </p>
          <p className="text-[11px] leading-relaxed">{replayCopy.description}</p>
        </div>
      )}
    </div>
  );
}
