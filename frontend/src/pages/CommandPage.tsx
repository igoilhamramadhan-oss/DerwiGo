import { useCallback, useEffect, useRef, useState } from 'react';

import { AgentThoughtTracePanel } from '../components/command/AgentThoughtTracePanel';
import { BranchHealthGrid } from '../components/command/BranchHealthGrid';
import {
  HitlDecisionCard,
  type ActiveHitlAction,
  type HitlStatusFilter,
  type PendingOverrideState,
  type RejectSubmitOutcome,
} from '../components/command/HitlDecisionCard';
import { WhatIfSimulatorPanel } from '../components/command/WhatIfSimulatorPanel';
import { useDemoSession } from '../context/DemoSessionContext';
import {
  approveHitlDraft,
  editAndApproveHitlDraft,
  extractCooldownRetrySeconds,
  extractOverrideConfirmationDetail,
  extractPreflightStaleDetail,
  fetchAgentRunStatus,
  fetchHealth,
  fetchHitlQueue,
  getApiBaseUrl,
  openAgentRunStream,
  rejectHitlDraft,
  replanHitlDraft,
  resetDemoSimulation,
  retryAgentRun,
  triggerWhatIf,
} from '../lib/api';
import type {
  AgentRunMode,
  AgentRunStartResponse,
  AgentTraceEvent,
  DemoStatusResponse,
  HealthCheckKind,
  HealthCheckResult,
  HitlApproveResponse,
  HitlDraftResponse,
  HitlEditApproveRequest,
  HitlRejectRequest,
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

function indexTraceEvents(events: AgentTraceEvent[]): Partial<Record<number, AgentTraceEvent>> {
  const mapped: Partial<Record<number, AgentTraceEvent>> = {};
  for (const event of events) {
    mapped[event.step_index] = event;
  }
  return mapped;
}

function preserveStepsUpTo(
  previous: Partial<Record<number, AgentTraceEvent>>,
  checkpointStep: number,
): Partial<Record<number, AgentTraceEvent>> {
  const kept: Partial<Record<number, AgentTraceEvent>> = {};
  for (const [key, value] of Object.entries(previous)) {
    const stepIndex = Number(key);
    if (value && stepIndex <= checkpointStep) {
      kept[stepIndex] = value;
    }
  }
  return kept;
}

export function CommandPage() {
  const apiBaseUrl = getApiBaseUrl();
  const {
    sessionToken,
    demoStatus,
    isStatusLoading,
    cooldownRemainingSeconds,
    role,
    branchesState,
    retryBranches,
    applyDemoStatus,
    applyCooldownSeconds,
    refreshDemoStatus,
  } = useDemoSession();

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
  const [failedRunId, setFailedRunId] = useState<string | null>(null);
  const [checkpointStep, setCheckpointStep] = useState(0);
  const [isRetryingRun, setIsRetryingRun] = useState(false);

  const [whatIfError, setWhatIfError] = useState<string | null>(null);
  const [cooldownNotice, setCooldownNotice] = useState<{
    target: 'WHATIF' | 'HITL';
    message: string;
  } | null>(null);
  const [resetError, setResetError] = useState<string | null>(null);
  const [isResetting, setIsResetting] = useState(false);
  const [resetSuccessMessage, setResetSuccessMessage] = useState<string | null>(null);

  const [activeHitlAction, setActiveHitlAction] = useState<ActiveHitlAction>(null);
  const [hitlActionError, setHitlActionError] = useState<string | null>(null);
  const [approveResult, setApproveResult] = useState<HitlApproveResponse | null>(null);
  const [rejectNotice, setRejectNotice] = useState<string | null>(null);
  const [staleReasonsByDraftId, setStaleReasonsByDraftId] = useState<Record<string, string[]>>({});
  const [pendingOverride, setPendingOverride] = useState<PendingOverrideState | null>(null);

  const isMountedRef = useRef(true);
  const activeRunIdRef = useRef<string | null>(null);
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
      activeRunIdRef.current = null;
      closeStreamRef.current?.();
      closeStreamRef.current = null;
    };
  }, [runHealthCheck, loadHitlQueue]);

  const canMutate = demoStatus.session_active && role === 'MANAGER';
  const isAgentBusy = isStreaming || isRetryingRun;
  const isCooldownActive = cooldownRemainingSeconds > 0;
  const isLoadingHealth = connection.status === 'loading';
  const activeHealth = connection.status === 'ready' ? connection.result : null;
  const activeHealthBadge = activeHealth ? HEALTH_BADGE_MAP[activeHealth.kind] : null;

  useEffect(() => {
    if (cooldownRemainingSeconds === 0) {
      setCooldownNotice(null);
    }
  }, [cooldownRemainingSeconds]);

  const syncQuotaAfterTrigger = useCallback(
    (quotaStatus?: DemoStatusResponse | null) => {
      if (quotaStatus) {
        applyDemoStatus(quotaStatus);
        return;
      }
      void refreshDemoStatus();
    },
    [applyDemoStatus, refreshDemoStatus],
  );

  const handleCooldown429 = useCallback(
    (
      detail: Record<string, unknown> | null | undefined,
      message: string,
      target: 'WHATIF' | 'HITL',
    ) => {
      const retrySeconds = extractCooldownRetrySeconds(detail);
      applyCooldownSeconds(retrySeconds);
      setCooldownNotice({ target, message });
    },
    [applyCooldownSeconds],
  );

  const syncDisconnectedRun = useCallback(
    async (runId: string, fallbackMessage: string) => {
      const statusResult = await fetchAgentRunStatus(runId, apiBaseUrl);
      if (!isMountedRef.current || activeRunIdRef.current !== runId) {
        return;
      }

      if (statusResult.ok) {
        const runData = statusResult.data;
        if (runData.events.length > 0) {
          setStepsByIndex(indexTraceEvents(runData.events));
        }
        setCheckpointStep(runData.checkpoint_step);
        setRunMode(runData.mode);
        if (runData.mode === 'REPLAY_MODE') {
          setReplayActive(true);
        }

        if (runData.status === 'INTERRUPTED_HITL') {
          setFailedRunId(null);
          setStreamError(null);
          setIsStreaming(false);
          setActiveScenario(null);
          setStatusFilter((prev) =>
            prev === 'COMPLETED' || prev === 'STALE_REPLAN_REQUIRED' ? 'ALL' : prev,
          );
          void loadHitlQueue(runData.draft_id ?? undefined);
          return;
        }

        setFailedRunId(runId);
        if (runData.status === 'FAILED') {
          setStreamError(runData.error_message || fallbackMessage);
        } else {
          setStreamError(
            'Aliran SSE terputus saat agen masih memproses. Klik Retry untuk menyinkronkan atau melanjutkan dari checkpoint.',
          );
        }
        setIsStreaming(false);
        setActiveScenario(null);
        return;
      }

      setFailedRunId(runId);
      setStreamError(fallbackMessage);
      setIsStreaming(false);
      setActiveScenario(null);
    },
    [apiBaseUrl, loadHitlQueue],
  );

  const startAgentStream = useCallback(
    (
      startData: AgentRunStartResponse,
      options?: { preservePreviousSteps?: boolean; scenarioCode?: WhatIfScenarioCode | null },
    ) => {
      closeStreamRef.current?.();
      closeStreamRef.current = null;

      activeRunIdRef.current = startData.run_id;
      setFailedRunId(null);
      setStreamError(null);
      setRunMode(startData.mode);
      setReplayActive(startData.mode === 'REPLAY_MODE');
      setCheckpointStep(startData.checkpoint_step);
      setIsStreaming(true);
      setActiveScenario(options?.scenarioCode ?? null);

      if (options?.preservePreviousSteps) {
        setStepsByIndex((prev) => preserveStepsUpTo(prev, startData.checkpoint_step));
      } else {
        setStepsByIndex({});
      }

      closeStreamRef.current = openAgentRunStream(
        startData.stream_url,
        {
          onEvent: (event) => {
            if (!isMountedRef.current || activeRunIdRef.current !== startData.run_id) {
              return;
            }
            setStepsByIndex((prev) => ({ ...prev, [event.step_index]: event }));
            if (event.status === 'COMPLETED' || event.status === 'REPLAYED') {
              setCheckpointStep((prev) => Math.max(prev, event.step_index));
            }
            if (event.replay_mode) {
              setReplayActive(true);
            }
          },
          onTerminal: (event) => {
            closeStreamRef.current = null;
            if (!isMountedRef.current || activeRunIdRef.current !== startData.run_id) {
              return;
            }
            setIsStreaming(false);
            setActiveScenario(null);

            if (event.status === 'FAILED') {
              setFailedRunId(startData.run_id);
              setStreamError(
                event.summary || 'Eksekusi agen gagal sebelum menyusun draf keputusan HITL.',
              );
              return;
            }

            if (event.status === 'INTERRUPTED_HITL') {
              setFailedRunId(null);
              setStatusFilter((prev) =>
                prev === 'COMPLETED' || prev === 'STALE_REPLAN_REQUIRED' ? 'ALL' : prev,
              );
              void loadHitlQueue(event.draft_id ?? undefined);
            }
          },
          onError: (message) => {
            closeStreamRef.current = null;
            if (!isMountedRef.current || activeRunIdRef.current !== startData.run_id) {
              return;
            }
            void syncDisconnectedRun(startData.run_id, message);
          },
        },
        apiBaseUrl,
      );
    },
    [apiBaseUrl, loadHitlQueue, syncDisconnectedRun],
  );

  const handleSelectDraft = (draftId: string) => {
    setSelectedDraftId(draftId);
    setHitlActionError(null);
    setRejectNotice(null);
  };

  const applyStaleConflict = (
    draftId: string,
    detail: Record<string, unknown> | null | undefined,
  ) => {
    const staleDetail = extractPreflightStaleDetail(detail, draftId);
    setStaleReasonsByDraftId((prev) => ({
      ...prev,
      [draftId]: staleDetail.reasons,
    }));
    setPendingOverride(null);
    setHitlActionError(null);
    setApproveResult(null);
    setHitlState((prev) => ({
      status: 'ready',
      items: prev.items.map((item) =>
        item.draft_id === draftId
          ? {
              ...item,
              status: 'STALE_REPLAN_REQUIRED',
              badges: [
                ...item.badges.filter(
                  (badge) => badge !== 'PENDING_APPROVAL' && badge !== 'STALE_REPLAN_REQUIRED',
                ),
                'STALE_REPLAN_REQUIRED',
              ],
            }
          : item,
      ),
    }));
    setSelectedDraftId(draftId);
    setStatusFilter((prev) => (prev === 'PENDING_APPROVAL' ? 'STALE_REPLAN_REQUIRED' : prev));
    void loadHitlQueue(draftId);
  };

  const applyApprovalSuccess = (data: HitlApproveResponse) => {
    const updatedDraft = data.draft;
    setHitlState((prev) => ({
      status: 'ready',
      items: prev.items.map((item) =>
        item.draft_id === updatedDraft.draft_id ? updatedDraft : item,
      ),
    }));
    setSelectedDraftId(updatedDraft.draft_id);
    setApproveResult(data);
    setRejectNotice(null);
    setHitlActionError(null);
    setPendingOverride(null);
    setStatusFilter((prev) => (prev === 'PENDING_APPROVAL' ? 'ALL' : prev));
    void retryBranches();
  };

  const handleTriggerScenario = async (scenarioCode: Exclude<WhatIfScenarioCode, 'CUSTOM'>) => {
    if (!canMutate || isAgentBusy || isResetting || isCooldownActive) {
      return;
    }

    setWhatIfError(null);
    setCooldownNotice(null);
    setResetError(null);
    setResetSuccessMessage(null);
    setHitlActionError(null);
    setApproveResult(null);
    setRejectNotice(null);
    setPendingOverride(null);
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
      if (startResult.status === 429 && startResult.code === 'COOLDOWN_ACTIVE') {
        handleCooldown429(startResult.detail, startResult.message, 'WHATIF');
        return;
      }
      setWhatIfError(formatAuthAwareError(startResult.status, startResult.message));
      return;
    }

    syncQuotaAfterTrigger(startResult.data.quota_status);
    startAgentStream(startResult.data, { preservePreviousSteps: false, scenarioCode });
  };

  const handleRetryRun = async () => {
    if (!canMutate || !failedRunId || isStreaming || isRetryingRun) {
      return;
    }

    const targetRunId = failedRunId;
    setIsRetryingRun(true);
    const result = await retryAgentRun(targetRunId, sessionToken, apiBaseUrl);
    if (!isMountedRef.current) {
      return;
    }
    setIsRetryingRun(false);

    if (!result.ok) {
      if (result.code === 'AGENT_RUN_NOT_RETRYABLE') {
        activeRunIdRef.current = targetRunId;
        await syncDisconnectedRun(targetRunId, result.message);
        return;
      }
      setStreamError(formatAuthAwareError(result.status, result.message));
      return;
    }

    startAgentStream(result.data, { preservePreviousSteps: true });
  };

  const handleApproveDraft = async (draftId: string) => {
    if (!canMutate || activeHitlAction !== null || isAgentBusy) {
      return;
    }

    setActiveHitlAction('APPROVE');
    setHitlActionError(null);
    setRejectNotice(null);
    setResetSuccessMessage(null);

    const result = await approveHitlDraft(draftId, sessionToken, apiBaseUrl);
    if (!isMountedRef.current) {
      return;
    }
    setActiveHitlAction(null);

    if (!result.ok) {
      if (result.status === 409 && result.code === 'PREFLIGHT_STALE_REPLAN_REQUIRED') {
        applyStaleConflict(draftId, result.detail);
        return;
      }
      setHitlActionError(formatAuthAwareError(result.status, result.message));
      if (result.status === 409) {
        void loadHitlQueue(draftId);
      }
      return;
    }

    applyApprovalSuccess(result.data);
  };

  const handleReplanDraft = async (draftId: string) => {
    if (!canMutate || activeHitlAction !== null || isAgentBusy || isCooldownActive) {
      return;
    }

    setActiveHitlAction('REPLAN');
    setHitlActionError(null);
    setCooldownNotice(null);
    setRejectNotice(null);
    setApproveResult(null);
    setResetSuccessMessage(null);

    const result = await replanHitlDraft(draftId, sessionToken, apiBaseUrl);
    if (!isMountedRef.current) {
      return;
    }
    setActiveHitlAction(null);

    if (!result.ok) {
      if (result.status === 429 && result.code === 'COOLDOWN_ACTIVE') {
        handleCooldown429(result.detail, result.message, 'HITL');
        return;
      }
      setHitlActionError(formatAuthAwareError(result.status, result.message));
      if (result.status === 409) {
        void loadHitlQueue(draftId);
      }
      return;
    }

    setStaleReasonsByDraftId((prev) => {
      const next = { ...prev };
      delete next[draftId];
      return next;
    });
    syncQuotaAfterTrigger(result.data.quota_status);
    startAgentStream(result.data, { preservePreviousSteps: false });
  };

  const handleEditApproveDraft = async (draftId: string, payload: HitlEditApproveRequest) => {
    if (!canMutate || activeHitlAction !== null || isAgentBusy) {
      return;
    }

    setActiveHitlAction('EDIT');
    setHitlActionError(null);
    setRejectNotice(null);
    setResetSuccessMessage(null);

    const result = await editAndApproveHitlDraft(draftId, payload, sessionToken, apiBaseUrl);
    if (!isMountedRef.current) {
      return;
    }
    setActiveHitlAction(null);

    if (!result.ok) {
      if (result.status === 409 && result.code === 'OVERRIDE_CONFIRMATION_REQUIRED') {
        setPendingOverride({
          draftId,
          payload,
          detail: extractOverrideConfirmationDetail(result.detail, draftId),
        });
        return;
      }
      if (result.status === 409 && result.code === 'PREFLIGHT_STALE_REPLAN_REQUIRED') {
        applyStaleConflict(draftId, result.detail);
        return;
      }
      setHitlActionError(formatAuthAwareError(result.status, result.message));
      if (result.status === 409 && result.code === 'HITL_DRAFT_ALREADY_PROCESSED') {
        setPendingOverride(null);
        void loadHitlQueue(draftId);
      }
      return;
    }

    applyApprovalSuccess(result.data);
  };

  const handleConfirmOverride = async () => {
    if (!pendingOverride) {
      return;
    }
    await handleEditApproveDraft(pendingOverride.draftId, {
      ...pendingOverride.payload,
      confirm_override: true,
    });
  };

  const handleCancelOverride = () => {
    setPendingOverride(null);
    setHitlActionError(null);
  };

  const handleRejectDraft = async (
    draftId: string,
    payload: HitlRejectRequest,
  ): Promise<RejectSubmitOutcome> => {
    if (!canMutate || activeHitlAction !== null || isAgentBusy) {
      return { succeeded: false, openManualEdit: false };
    }

    setActiveHitlAction('REJECT');
    setHitlActionError(null);
    setCooldownNotice(null);
    setApproveResult(null);
    setRejectNotice(null);
    setResetSuccessMessage(null);

    const result = await rejectHitlDraft(draftId, payload, sessionToken, apiBaseUrl);
    if (!isMountedRef.current) {
      return { succeeded: false, openManualEdit: false };
    }
    setActiveHitlAction(null);

    if (!result.ok) {
      if (result.status === 429 && result.code === 'COOLDOWN_ACTIVE') {
        handleCooldown429(result.detail, result.message, 'HITL');
        return { succeeded: false, openManualEdit: false };
      }
      setHitlActionError(formatAuthAwareError(result.status, result.message));
      if (result.status === 409) {
        void loadHitlQueue(draftId);
      }
      return { succeeded: false, openManualEdit: false };
    }

    const updatedDraft = result.data.draft;
    setHitlState((prev) => ({
      status: 'ready',
      items: prev.items.map((item) =>
        item.draft_id === updatedDraft.draft_id ? updatedDraft : item,
      ),
    }));
    setSelectedDraftId(updatedDraft.draft_id);

    if (result.data.quota_status || result.data.replan_run_id) {
      syncQuotaAfterTrigger(result.data.quota_status);
    }

    if (result.data.replan_run_id && result.data.stream_url) {
      setRejectNotice(result.data.message);
      startAgentStream(
        {
          run_id: result.data.replan_run_id,
          stream_url: result.data.stream_url,
          mode: result.data.mode ?? 'REPLAY_MODE',
          checkpoint_step: 0,
        },
        { preservePreviousSteps: false },
      );
      return { succeeded: true, openManualEdit: false };
    }

    if (result.data.manual_adjustment_required && updatedDraft.status === 'PENDING_APPROVAL') {
      return { succeeded: true, openManualEdit: true };
    }

    setRejectNotice(result.data.message);
    setStatusFilter((prev) => (prev === 'PENDING_APPROVAL' ? 'ALL' : prev));
    return { succeeded: true, openManualEdit: false };
  };

  const handleConfirmReset = async (): Promise<boolean> => {
    if (!canMutate || isAgentBusy || isResetting) {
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
    activeRunIdRef.current = null;

    setWhatIfError(null);
    setStepsByIndex({});
    setRunMode(null);
    setReplayActive(false);
    setStreamError(null);
    setFailedRunId(null);
    setCheckpointStep(0);
    setActiveHitlAction(null);
    setHitlActionError(null);
    setApproveResult(null);
    setRejectNotice(null);
    setStaleReasonsByDraftId({});
    setPendingOverride(null);
    setSelectedDraftId(null);
    setStatusFilter('ALL');
    setResetSuccessMessage(result.data.message);

    void loadHitlQueue();
    void retryBranches();
    void refreshDemoStatus();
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
            demoStatus={demoStatus}
            isStatusLoading={isStatusLoading}
            cooldownRemainingSeconds={cooldownRemainingSeconds}
            cooldownNotice={
              isCooldownActive && cooldownNotice?.target === 'WHATIF'
                ? cooldownNotice.message
                : null
            }
            role={role}
            isStreaming={isAgentBusy}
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
            canMutate={canMutate}
            canRetry={Boolean(failedRunId)}
            isRetrying={isRetryingRun}
            checkpointStep={checkpointStep}
            onRetryRun={handleRetryRun}
          />
        </div>

        <div className="order-1 lg:sticky lg:top-20 lg:order-3 lg:col-span-7 lg:self-start">
          <HitlDecisionCard
            apiBaseUrl={apiBaseUrl}
            queueStatus={hitlState.status}
            queueError={hitlState.status === 'error' ? hitlState.message : null}
            allDrafts={hitlState.items}
            statusFilter={statusFilter}
            selectedDraftId={selectedDraftId}
            canMutate={canMutate}
            isStreaming={isAgentBusy}
            cooldownRemainingSeconds={cooldownRemainingSeconds}
            hitlCooldownNotice={
              isCooldownActive && cooldownNotice?.target === 'HITL'
                ? cooldownNotice.message
                : null
            }
            activeHitlAction={activeHitlAction}
            hitlActionError={hitlActionError}
            approveResult={approveResult}
            rejectNotice={rejectNotice}
            staleReasonsByDraftId={staleReasonsByDraftId}
            pendingOverride={pendingOverride}
            onFilterChange={setStatusFilter}
            onSelectDraft={handleSelectDraft}
            onRetryQueue={() => void loadHitlQueue()}
            onClearActionError={() => setHitlActionError(null)}
            onApproveDraft={handleApproveDraft}
            onReplanDraft={handleReplanDraft}
            onEditApproveDraft={handleEditApproveDraft}
            onConfirmOverride={handleConfirmOverride}
            onCancelOverride={handleCancelOverride}
            onRejectDraft={handleRejectDraft}
          />
        </div>
      </div>
    </div>
  );
}
