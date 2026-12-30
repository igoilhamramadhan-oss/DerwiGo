import { useCallback, useEffect, useRef, useState } from 'react';

import { AgentThoughtTracePanel } from '../components/command/AgentThoughtTracePanel';
import { BranchHealthGrid } from '../components/command/BranchHealthGrid';
import {
  HitlDecisionCard,
  type HitlStatusFilter,
} from '../components/command/HitlDecisionCard';
import { WhatIfSimulatorPanel } from '../components/command/WhatIfSimulatorPanel';
import { useDemoSession } from '../context/DemoSessionContext';
import {
  approveHitlDraft,
  fetchHealth,
  fetchHitlQueue,
  getApiBaseUrl,
  openAgentRunStream,
  resetDemoSimulation,
  triggerWhatIf,
} from '../lib/api';
import type {
  AgentRunMode,
  AgentTraceEvent,
  HealthCheckKind,
  HealthCheckResult,
  HitlApproveResponse,
  HitlDraftResponse,
  WhatIfScenarioCode,
} from '../types/api';

type ConnectionState =
  | { status: 'loading' }
  | { status: 'ready'; result: HealthCheckResult };

type HitlQueueState =
  | { status: 'loading'; items: HitlDraftResponse[] }
  | { status: 'ready'; items: HitlDraftResponse[] }
  | { status: 'error'; items: HitlDraftResponse[]; message: string };

const HEALTH_BADGE_MAP: Record<HealthCheckKind, { label: string; badgeClass: string }> = {
  connected: { label: 'CONNECTED', badgeClass: 'badge-safe' },
  degraded: { label: 'DEGRADED', badgeClass: 'badge-pending' },
  timeout: { label: 'TIMEOUT', badgeClass: 'badge-override' },
  offline: { label: 'OFFLINE', badgeClass: 'badge-override' },
};

function formatAuthAwareError(status: number | undefined, message: string): string {
  if (status === 401) {
    return `${message} Silakan aktifkan ulang Sesi Demo (1-Klik) di bilah atas.`;
  }
  return message;
}

export function CommandPage() {
  const apiBaseUrl = getApiBaseUrl();
  const { sessionToken, demoStatus, role, branchesState, retryBranches } = useDemoSession();

  const [connection, setConnection] = useState<ConnectionState>({ status: 'loading' });
  const [hitlState, setHitlState] = useState<HitlQueueState>({ status: 'loading', items: [] });
  const [statusFilter, setStatusFilter] = useState<HitlStatusFilter>('ALL');
  const [selectedDraftId, setSelectedDraftId] = useState<string | null>(null);

  const [isStreaming, setIsStreaming] = useState(false);
  const [activeScenario, setActiveScenario] = useState<WhatIfScenarioCode | null>(null);
  const [runMode, setRunMode] = useState<AgentRunMode | null>(null);
  const [replayActive, setReplayActive] = useState(false);
  const [stepsByIndex, setStepsByIndex] = useState<Partial<Record<number, AgentTraceEvent>>>({});
  const [streamError, setStreamError] = useState<string | null>(null);

  const [whatIfError, setWhatIfError] = useState<string | null>(null);
  const [resetError, setResetError] = useState<string | null>(null);
  const [isResetting, setIsResetting] = useState(false);
  const [resetSuccessMessage, setResetSuccessMessage] = useState<string | null>(null);

  const [isApproving, setIsApproving] = useState(false);
  const [approveError, setApproveError] = useState<string | null>(null);
  const [approveResult, setApproveResult] = useState<HitlApproveResponse | null>(null);

  const isMountedRef = useRef(true);
  const closeStreamRef = useRef<(() => void) | null>(null);

  const runHealthCheck = useCallback(async () => {
    setConnection({ status: 'loading' });
    const result = await fetchHealth(apiBaseUrl);
    if (!isMountedRef.current) {
      return;
    }
    setConnection({ status: 'ready', result });
  }, [apiBaseUrl]);

  const loadHitlQueue = useCallback(
    async (preferredDraftId?: string) => {
      setHitlState((prev) => ({ status: 'loading', items: prev.items }));
      const result = await fetchHitlQueue(undefined, apiBaseUrl);
      if (!isMountedRef.current) {
        return;
      }
      if (!result.ok) {
        setHitlState({ status: 'error', items: [], message: result.message });
        return;
      }

      setHitlState({ status: 'ready', items: result.data });
      setSelectedDraftId((prevId) => {
        if (preferredDraftId && result.data.some((d) => d.draft_id === preferredDraftId)) {
          return preferredDraftId;
        }
        if (prevId && result.data.some((d) => d.draft_id === prevId)) {
          return prevId;
        }
        const firstPending = result.data.find((d) => d.status === 'PENDING_APPROVAL');
        return firstPending?.draft_id ?? result.data[0]?.draft_id ?? null;
      });
    },
    [apiBaseUrl],
  );

  useEffect(() => {
    isMountedRef.current = true;
    void runHealthCheck();
    void loadHitlQueue();

    return () => {
      isMountedRef.current = false;
      closeStreamRef.current?.();
      closeStreamRef.current = null;
    };
  }, [runHealthCheck, loadHitlQueue]);

  const canMutate = demoStatus.session_active && role === 'MANAGER';
  const isLoadingHealth = connection.status === 'loading';
  const activeHealth = connection.status === 'ready' ? connection.result : null;
  const activeHealthBadge = activeHealth ? HEALTH_BADGE_MAP[activeHealth.kind] : null;

  const handleSelectDraft = (draftId: string) => {
    setSelectedDraftId(draftId);
    setApproveError(null);
  };

  const handleTriggerScenario = async (scenarioCode: Exclude<WhatIfScenarioCode, 'CUSTOM'>) => {
    if (!canMutate || isStreaming || isResetting) {
      return;
    }

    closeStreamRef.current?.();
    closeStreamRef.current = null;

    setWhatIfError(null);
    setResetError(null);
    setResetSuccessMessage(null);
    setApproveError(null);
    setApproveResult(null);
    setStreamError(null);
    setRunMode(null);
    setReplayActive(false);
    setStepsByIndex({});
    setIsStreaming(true);
    setActiveScenario(scenarioCode);

    const startResult = await triggerWhatIf(
      { scenario_code: scenarioCode },
      sessionToken,
      apiBaseUrl,
    );

    if (!isMountedRef.current) {
      return;
    }

    if (!startResult.ok) {
      setIsStreaming(false);
      setActiveScenario(null);
      setWhatIfError(formatAuthAwareError(startResult.status, startResult.message));
      return;
    }

    setRunMode(startResult.data.mode);
    setReplayActive(startResult.data.mode === 'REPLAY_MODE');

    closeStreamRef.current = openAgentRunStream(
      startResult.data.stream_url,
      {
        onEvent: (event) => {
          if (!isMountedRef.current) {
            return;
          }
          setStepsByIndex((prev) => ({ ...prev, [event.step_index]: event }));
          if (event.replay_mode) {
            setReplayActive(true);
          }
        },
        onTerminal: (event) => {
          closeStreamRef.current = null;
          if (!isMountedRef.current) {
            return;
          }
          setIsStreaming(false);
          setActiveScenario(null);

          if (event.status === 'FAILED') {
            setStreamError(
              event.summary || 'Eksekusi agen gagal sebelum menyusun draf keputusan HITL.',
            );
            return;
          }

          if (event.status === 'INTERRUPTED_HITL') {
            setStatusFilter((prev) => (prev === 'APPROVED' ? 'ALL' : prev));
            void loadHitlQueue(event.draft_id ?? undefined);
          }
        },
        onError: (message) => {
          closeStreamRef.current = null;
          if (!isMountedRef.current) {
            return;
          }
          setIsStreaming(false);
          setActiveScenario(null);
          setStreamError(message);
        },
      },
      apiBaseUrl,
    );
  };

  const handleApproveDraft = async (draftId: string) => {
    if (!canMutate || isApproving) {
      return;
    }

    setIsApproving(true);
    setApproveError(null);
    setResetSuccessMessage(null);

    const result = await approveHitlDraft(draftId, sessionToken, apiBaseUrl);
    if (!isMountedRef.current) {
      return;
    }
    setIsApproving(false);

    if (!result.ok) {
      setApproveError(formatAuthAwareError(result.status, result.message));
      if (result.status === 409) {
        void loadHitlQueue(draftId);
      }
      return;
    }

    const updatedDraft = result.data.draft;
    setHitlState((prev) => ({
      status: 'ready',
      items: prev.items.map((item) =>
        item.draft_id === updatedDraft.draft_id ? updatedDraft : item,
      ),
    }));
    setSelectedDraftId(updatedDraft.draft_id);
    setApproveResult(result.data);
    // Keep the newly approved card and ticket IDs visible if user was on the Menunggu tab.
    setStatusFilter((prev) => (prev === 'PENDING_APPROVAL' ? 'ALL' : prev));
    void retryBranches();
  };

  const handleConfirmReset = async (): Promise<boolean> => {
    if (!canMutate || isStreaming || isResetting) {
      return false;
    }

    setIsResetting(true);
    setResetError(null);
    setResetSuccessMessage(null);

    const result = await resetDemoSimulation(sessionToken, apiBaseUrl);
    if (!isMountedRef.current) {
      return false;
    }
    setIsResetting(false);

    if (!result.ok) {
      setResetError(formatAuthAwareError(result.status, result.message));
      return false;
    }

    closeStreamRef.current?.();
    closeStreamRef.current = null;

    setWhatIfError(null);
    setStepsByIndex({});
    setRunMode(null);
    setReplayActive(false);
    setStreamError(null);
    setApproveResult(null);
    setApproveError(null);
    setSelectedDraftId(null);
    setStatusFilter('ALL');
    setResetSuccessMessage(result.data.message);

    void loadHitlQueue();
    void retryBranches();
    return true;
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 border-b border-border-subtle pb-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="min-w-0">
          <h1
            className="text-2xl font-extrabold tracking-tight text-text-primary sm:text-[28px]"
            style={{ fontFamily: 'var(--font-display)' }}
          >
            Layar Komando Terpadu
          </h1>
          <p className="mt-1 max-w-2xl text-sm text-text-secondary">
            Pantau kesehatan stok 3 cabang, picu skenario What-If, dan sahkan pengadaan anti-waste
            secara langsung.
          </p>
        </div>

        <section
          aria-label="Status koneksi layanan backend"
          aria-live="polite"
          className="ledger-card flex flex-col gap-2 border border-border-subtle bg-bg-card px-3.5 py-2.5 sm:flex-row sm:items-center sm:justify-between lg:shrink-0"
        >
          <div className="min-w-0 space-y-0.5">
            <div className="flex flex-wrap items-center gap-2">
              {isLoadingHealth ? (
                <span className="inline-flex items-center rounded-sm border border-border-strong bg-bg-inset px-2 py-0.5 font-mono text-xs font-semibold text-text-secondary">
                  MEMERIKSA
                </span>
              ) : (
                activeHealthBadge && (
                  <span
                    className={`${activeHealthBadge.badgeClass} inline-flex items-center rounded-sm border px-2 py-0.5 font-mono text-xs font-semibold`}
                  >
                    {activeHealthBadge.label}
                  </span>
                )
              )}

              {activeHealth && (
                <span className="ledger-tabular font-mono text-xs text-text-muted">
                  {activeHealth.data ? `DB: ${activeHealth.data.database} · ` : ''}
                  {activeHealth.checkedAt}
                </span>
              )}
            </div>

            <p className="text-xs text-text-secondary">
              {isLoadingHealth
                ? 'Memeriksa koneksi backend dan database...'
                : activeHealth?.message}
            </p>
          </div>

          <button
            type="button"
            onClick={() => void runHealthCheck()}
            disabled={isLoadingHealth}
            className="ledger-focus-ring inline-flex min-h-11 shrink-0 items-center justify-center rounded-md border border-border-strong bg-bg-card px-3 text-xs font-semibold text-text-primary transition-colors hover:bg-bg-subtle disabled:opacity-55 sm:min-h-9"
          >
            Coba Hubungkan Ulang
          </button>
        </section>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="order-3 lg:order-1 lg:col-span-12">
          <BranchHealthGrid
            status={branchesState.status}
            branches={branchesState.status === 'ready' ? branchesState.items : []}
            errorMessage={branchesState.status === 'error' ? branchesState.message : undefined}
            onRetry={() => void retryBranches()}
          />
        </div>

        <div className="order-2 space-y-5 lg:order-2 lg:col-span-5">
          <WhatIfSimulatorPanel
            sessionActive={demoStatus.session_active}
            role={role}
            isStreaming={isStreaming}
            activeScenario={activeScenario}
            isResetting={isResetting}
            whatIfError={whatIfError}
            resetError={resetError}
            resetSuccessMessage={resetSuccessMessage}
            onClearResetError={() => setResetError(null)}
            onTriggerScenario={handleTriggerScenario}
            onConfirmReset={handleConfirmReset}
          />

          <AgentThoughtTracePanel
            runMode={runMode}
            replayActive={replayActive}
            isStreaming={isStreaming}
            stepsByIndex={stepsByIndex}
            streamError={streamError}
          />
        </div>

        <div className="order-1 lg:sticky lg:top-20 lg:order-3 lg:col-span-7 lg:self-start">
          <HitlDecisionCard
            queueStatus={hitlState.status}
            queueError={hitlState.status === 'error' ? hitlState.message : null}
            allDrafts={hitlState.items}
            statusFilter={statusFilter}
            selectedDraftId={selectedDraftId}
            canMutate={canMutate}
            isStreaming={isStreaming}
            isApproving={isApproving}
            approveError={approveError}
            approveResult={approveResult}
            onFilterChange={setStatusFilter}
            onSelectDraft={handleSelectDraft}
            onRetryQueue={() => void loadHitlQueue()}
            onApproveDraft={handleApproveDraft}
          />
        </div>
      </div>
    </div>
  );
}
