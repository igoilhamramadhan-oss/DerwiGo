import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import AgentThoughtTrace from '../components/AgentThoughtTrace';
import BranchHealthCards from '../components/BranchHealthCards';
import HitlDecisionCard from '../components/HitlDecisionCard';
import WhatIfSimulatorPanel from '../components/WhatIfSimulatorPanel';
import {
  ApiError,
  approveHitlDraft,
  fetchBranches,
  fetchHitlDraft,
  fetchHitlQueue,
  fetchIngredients,
  fetchSuppliers,
  getApiBaseUrl,
  isMockApiEnabled,
  resetSimulation,
  startWhatIfRun,
} from '../lib/api';
import { runMockAgentStream } from '../lib/commandMock';
import { createReferenceMaps } from '../lib/format';
import { streamAgentEvents } from '../lib/sse';
import type {
  AgentTraceEvent,
  BranchSummary,
  HitlDraft,
  Ingredient,
  Supplier,
  WhatIfScenarioCode,
} from '../types/api';

type PresetScenario = Exclude<WhatIfScenarioCode, 'CUSTOM'>;

export interface CommandCenterPageProps {
  demoSessionActive?: boolean;
  demoSessionToken?: string | null;
  baseUrl?: string;
}

function getFriendlyError(error: unknown, fallback: string): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error && error.message.trim()) return fallback;
  return fallback;
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError';
}

function pickFeaturedDraft(queue: HitlDraft[]): HitlDraft | null {
  const pending = queue.find((item) => item.status === 'PENDING_APPROVAL');
  return pending ?? queue[0] ?? null;
}

export default function CommandCenterPage({
  demoSessionActive = false,
  demoSessionToken = null,
  baseUrl,
}: CommandCenterPageProps) {
  const resolvedBaseUrl = getApiBaseUrl(baseUrl);
  const streamAbortRef = useRef<AbortController | null>(null);
  const approveInFlightRef = useRef(false);

  const [branches, setBranches] = useState<BranchSummary[]>([]);
  const [ingredients, setIngredients] = useState<Ingredient[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [activeDraft, setActiveDraft] = useState<HitlDraft | null>(null);

  const [isInitialLoading, setIsInitialLoading] = useState(true);
  const [branchesError, setBranchesError] = useState<string | null>(null);

  const [traceEvents, setTraceEvents] = useState<AgentTraceEvent[]>([]);
  const [activeScenario, setActiveScenario] = useState<PresetScenario | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [simulatorError, setSimulatorError] = useState<string | null>(null);
  const [traceError, setTraceError] = useState<string | null>(null);

  const [isResetting, setIsResetting] = useState(false);
  const [isApproving, setIsApproving] = useState(false);
  const [hitlError, setHitlError] = useState<string | null>(null);
  const [hitlSuccess, setHitlSuccess] = useState<string | null>(null);

  const refs = useMemo(
    () => createReferenceMaps(branches, ingredients, suppliers),
    [branches, ingredients, suppliers],
  );

  const abortActiveStream = useCallback(() => {
    if (streamAbortRef.current) {
      streamAbortRef.current.abort();
      streamAbortRef.current = null;
    }
  }, []);

  const loadInitialData = useCallback(async () => {
    setIsInitialLoading(true);
    setBranchesError(null);

    const [branchesRes, ingredientsRes, suppliersRes, queueRes] =
      await Promise.allSettled([
        fetchBranches(resolvedBaseUrl),
        fetchIngredients(resolvedBaseUrl),
        fetchSuppliers(resolvedBaseUrl),
        fetchHitlQueue(resolvedBaseUrl),
      ]);

    if (branchesRes.status === 'fulfilled' && Array.isArray(branchesRes.value)) {
      setBranches(branchesRes.value);
    } else if (branchesRes.status === 'fulfilled') {
      setBranches([]);
      setBranchesError(
        'Format data cabang dari server tidak sesuai kontrak yang diharapkan.',
      );
    } else {
      setBranches([]);
      setBranchesError(
        getFriendlyError(
          branchesRes.reason,
          'Tidak dapat memuat status kesehatan cabang dari server.',
        ),
      );
    }

    // Master lookups are non-blocking: fallback safely to raw ID slugs when unavailable.
    setIngredients(
      ingredientsRes.status === 'fulfilled' && Array.isArray(ingredientsRes.value)
        ? ingredientsRes.value
        : [],
    );
    setSuppliers(
      suppliersRes.status === 'fulfilled' && Array.isArray(suppliersRes.value)
        ? suppliersRes.value
        : [],
    );

    if (queueRes.status === 'fulfilled' && Array.isArray(queueRes.value)) {
      setActiveDraft(pickFeaturedDraft(queueRes.value));
    } else {
      setActiveDraft(null);
    }

    setIsInitialLoading(false);
  }, [resolvedBaseUrl]);

  useEffect(() => {
    void loadInitialData();
    return () => {
      abortActiveStream();
    };
  }, [abortActiveStream, loadInitialData]);

  const handleTriggerScenario = useCallback(
    async (scenarioCode: PresetScenario) => {
      if (!demoSessionActive || isStreaming || isResetting) return;

      abortActiveStream();
      setActiveScenario(scenarioCode);
      setTraceEvents([]);
      setSimulatorError(null);
      setTraceError(null);
      setHitlError(null);
      setHitlSuccess(null);
      setIsStreaming(true);

      const controller = new AbortController();
      streamAbortRef.current = controller;
      let terminalDraftId: string | null = null;
      let failedInStream = false;

      const handleEvent = (event: AgentTraceEvent) => {
        setTraceEvents((prev) => {
          const withoutSameTool = prev.filter(
            (item) => item.tool_name !== event.tool_name,
          );
          return [...withoutSameTool, event].sort(
            (a, b) => a.step_index - b.step_index,
          );
        });
        if (event.status === 'INTERRUPTED_HITL' && event.draft_id) {
          terminalDraftId = event.draft_id;
        }
        if (event.status === 'FAILED') {
          failedInStream = true;
          setTraceError(event.summary || 'Evaluasi agen berhenti karena kendala teknis.');
        }
      };

      try {
        const started = await startWhatIfRun(
          { scenario_code: scenarioCode },
          demoSessionToken,
          resolvedBaseUrl,
        );

        if (isMockApiEnabled()) {
          await runMockAgentStream(started.run_id, handleEvent, controller.signal);
        } else {
          const streamUrl = started.stream_url.startsWith('http')
            ? started.stream_url
            : `${resolvedBaseUrl}${started.stream_url.startsWith('/') ? '' : '/'}${started.stream_url}`;
          await streamAgentEvents({
            url: streamUrl,
            sessionToken: demoSessionToken,
            signal: controller.signal,
            onEvent: handleEvent,
          });
        }

        if (failedInStream || controller.signal.aborted) {
          return;
        }

        if (terminalDraftId) {
          const draft = await fetchHitlDraft(terminalDraftId, resolvedBaseUrl);
          setActiveDraft(draft);
        } else {
          const queue = await fetchHitlQueue(resolvedBaseUrl);
          setActiveDraft(pickFeaturedDraft(queue));
        }
      } catch (error) {
        if (isAbortError(error) || controller.signal.aborted) {
          return;
        }
        const message = getFriendlyError(
          error,
          'Gagal menjalankan evaluasi agen. Silakan coba lagi.',
        );
        setTraceError(message);
        setSimulatorError(message);
      } finally {
        if (streamAbortRef.current === controller) {
          streamAbortRef.current = null;
        }
        setIsStreaming(false);
      }
    },
    [
      abortActiveStream,
      demoSessionActive,
      demoSessionToken,
      isResetting,
      isStreaming,
      resolvedBaseUrl,
    ],
  );

  const handleConfirmReset = useCallback(async () => {
    if (!demoSessionActive || isResetting) return;

    abortActiveStream();
    setIsStreaming(false);
    setIsResetting(true);
    setSimulatorError(null);
    setTraceError(null);
    setHitlError(null);
    setHitlSuccess(null);

    try {
      await resetSimulation(demoSessionToken, resolvedBaseUrl);
      setTraceEvents([]);
      setActiveScenario(null);
      setActiveDraft(null);
      await loadInitialData();
    } catch (error) {
      setSimulatorError(
        getFriendlyError(error, 'Gagal mereset data simulasi. Silakan coba lagi.'),
      );
    } finally {
      setIsResetting(false);
    }
  }, [abortActiveStream, demoSessionActive, demoSessionToken, isResetting, loadInitialData, resolvedBaseUrl]);

  const handleApproveDraft = useCallback(
    async (draftId: string) => {
      if (!demoSessionActive || approveInFlightRef.current) return;

      approveInFlightRef.current = true;
      setIsApproving(true);
      setHitlError(null);
      setHitlSuccess(null);

      try {
        const result = await approveHitlDraft(
          draftId,
          demoSessionToken,
          resolvedBaseUrl,
        );
        setActiveDraft((prev) =>
          prev && prev.draft_id === draftId
            ? {
                ...prev,
                status: result.status,
                badges: [
                  ...prev.badges.filter((badge) => badge !== 'PENDING_APPROVAL'),
                  prev.proposed_transfer_qty ? 'IN_TRANSIT' : 'RECEIVED',
                ],
              }
            : prev,
        );
        setHitlSuccess(
          'Keputusan berhasil disetujui. Instruksi operasional diteruskan ke tahap berikutnya.',
        );
        const updatedBranches = await fetchBranches(resolvedBaseUrl).catch(() => null);
        if (updatedBranches) {
          setBranches(updatedBranches);
        }
      } catch (error) {
        setHitlError(
          getFriendlyError(
            error,
            'Gagal menyetujui draf keputusan. Periksa kondisi stok lalu coba lagi.',
          ),
        );
      } finally {
        approveInFlightRef.current = false;
        setIsApproving(false);
      }
    },
    [demoSessionActive, demoSessionToken, resolvedBaseUrl],
  );

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="inline-flex items-center rounded-full border border-border-subtle bg-bg-subtle px-3 py-1 text-xs font-semibold tracking-wide text-text-secondary">
            Warm Culinary Ledger
          </p>
          <h1
            className="mt-2 text-2xl font-extrabold tracking-tight text-text-primary sm:text-3xl"
            style={{ fontFamily: 'var(--font-display)' }}
          >
            DerwiGo — Layar Komando
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Pantau stok 3 cabang, jalankan simulasi krisis, dan beri keputusan akhir di gerbang HITL.
          </p>
        </div>
      </header>

      <BranchHealthCards
        branches={branches}
        isLoading={isInitialLoading}
        errorMessage={branchesError}
        onRetry={() => void loadInitialData()}
      />

      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
        <div className="space-y-6 lg:col-span-5">
          <WhatIfSimulatorPanel
            demoSessionActive={demoSessionActive}
            isStreaming={isStreaming}
            isResetting={isResetting}
            activeScenario={activeScenario}
            errorMessage={simulatorError}
            onTriggerScenario={(code) => void handleTriggerScenario(code)}
            onConfirmReset={() => void handleConfirmReset()}
          />
          <AgentThoughtTrace
            events={traceEvents}
            isStreaming={isStreaming}
            errorMessage={traceError}
            onRetry={
              activeScenario && demoSessionActive
                ? () => void handleTriggerScenario(activeScenario)
                : null
            }
          />
        </div>

        <div className="lg:sticky lg:top-6 lg:col-span-7">
          <HitlDecisionCard
            draft={activeDraft}
            refs={refs}
            isLoading={isInitialLoading}
            demoSessionActive={demoSessionActive}
            isApproving={isApproving}
            errorMessage={hitlError}
            successMessage={hitlSuccess}
            onApprove={(draftId) => void handleApproveDraft(draftId)}
          />
        </div>
      </div>
    </div>
  );
}
