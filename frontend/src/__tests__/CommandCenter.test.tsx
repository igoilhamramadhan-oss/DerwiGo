import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '../App';
import type { AgentTraceEvent, BranchSummary, HitlDraftResponse } from '../types/api';

class MockEventSource {
  static instances: MockEventSource[] = [];

  readonly url: string;
  onmessage: ((event: MessageEvent<string>) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  close = vi.fn();

  constructor(url: string) {
    this.url = url;
    MockEventSource.instances.push(this);
  }

  emitData(raw: string): void {
    this.onmessage?.(new MessageEvent('message', { data: raw }));
  }

  emitEvent(payload: AgentTraceEvent): void {
    this.emitData(JSON.stringify(payload));
  }

  emitError(): void {
    this.onerror?.(new Event('error'));
  }

  static reset(): void {
    MockEventSource.instances = [];
  }
}

function makeBranches(allSafe: boolean = false): BranchSummary[] {
  return [
    {
      id: 'CBG-A',
      code: 'CBG-A',
      name: 'Dapur Pusat Kemang',
      location: 'Jakarta Selatan',
      transfer_cost_base_idr: 25000,
      health_status: allSafe ? 'SAFE' : 'CRITICAL',
      expiring_batch_count: 0,
      critical_ingredient_count: allSafe ? 0 : 1,
    },
    {
      id: 'CBG-B',
      code: 'CBG-B',
      name: 'Cabang Senopati',
      location: 'Jakarta Selatan',
      transfer_cost_base_idr: 25000,
      health_status: allSafe ? 'SAFE' : 'EXPIRING_SOON',
      expiring_batch_count: allSafe ? 0 : 1,
      critical_ingredient_count: 0,
    },
    {
      id: 'CBG-C',
      code: 'CBG-C',
      name: 'Cabang Tebet',
      location: 'Jakarta Selatan',
      transfer_cost_base_idr: 30000,
      health_status: 'SAFE',
      expiring_batch_count: 0,
      critical_ingredient_count: 0,
    },
  ];
}

function makeHitlDraft(overrides: Partial<HitlDraftResponse> = {}): HitlDraftResponse {
  return {
    draft_id: 'draft-101',
    run_id: 'run-101',
    status: 'PENDING_APPROVAL',
    snapshot_timestamp: '2026-12-29T07:21:07Z',
    target_branch_id: 'CBG-A',
    target_branch_name: 'Dapur Pusat Kemang',
    source_branch_id: 'CBG-B',
    source_branch_name: 'Cabang Senopati',
    locked_batch_id: 'BATCH-B-SLM-01',
    ingredient_id: 'BHM-SALMON',
    ingredient_name: 'Fillet Salmon Segar',
    ingredient_unit: 'kg',
    net_deficit_qty: 10,
    proposed_transfer_qty: 7.5,
    estimated_transfer_cost_idr: 25000,
    saved_waste_value_idr: 1387500,
    proposed_supplier_id: 'SUP-BACKUP',
    proposed_supplier_name: 'PT Pangan Cepat Jakarta',
    proposed_po_qty: 5,
    estimated_po_cost_idr: 1091500,
    waste_risk_warning: true,
    reject_count: 0,
    badges: ['PENDING_APPROVAL', 'EXPIRING_SOON', 'WASTE_RISK_WARNING'],
    reasoning_summary:
      'Prioritas transfer FEFO 7,50 kg dari BATCH-B-SLM-01 Cabang Senopati menekan risiko food waste senilai Rp 1.387.500.',
    created_at: '2026-12-29T07:21:07Z',
    ...overrides,
  };
}

function makeFiveTraceEvents(draftId: string, replayMode: boolean = false): AgentTraceEvent[] {
  const baseTs = '2026-12-29T07:21:0';
  return [
    {
      run_id: 'run-101',
      step_index: 1,
      tool_name: 'audit_inventory_and_pos',
      status: replayMode ? 'REPLAYED' : 'COMPLETED',
      summary: 'Defisit Fillet Salmon 10,00 kg terdeteksi di Dapur Pusat Kemang.',
      tool_output: null,
      draft_id: null,
      replay_mode: replayMode,
      timestamp: `${baseTs}2Z`,
    },
    {
      run_id: 'run-101',
      step_index: 2,
      tool_name: 'evaluate_internal_transfer',
      status: replayMode ? 'REPLAYED' : 'COMPLETED',
      summary: 'BATCH-B-SLM-01 layak FEFO, alokasi transfer 7,50 kg.',
      tool_output: null,
      draft_id: null,
      replay_mode: replayMode,
      timestamp: `${baseTs}3Z`,
    },
    {
      run_id: 'run-101',
      step_index: 3,
      tool_name: 'compare_supplier_catalog',
      status: replayMode ? 'REPLAYED' : 'COMPLETED',
      summary: 'PT Pangan Cepat Jakarta dipilih dengan MOQ 5,00 kg.',
      tool_output: null,
      draft_id: null,
      replay_mode: replayMode,
      timestamp: `${baseTs}4Z`,
    },
    {
      run_id: 'run-101',
      step_index: 4,
      tool_name: 'calculate_shelf_life_procurement',
      status: replayMode ? 'REPLAYED' : 'COMPLETED',
      summary: 'PO 5,00 kg memicu peringatan MOQ WASTE_RISK_WARNING.',
      tool_output: null,
      draft_id: null,
      replay_mode: replayMode,
      timestamp: `${baseTs}5Z`,
    },
    {
      run_id: 'run-101',
      step_index: 5,
      tool_name: 'stage_operational_drafts',
      status: 'INTERRUPTED_HITL',
      summary: 'Draf menunggu persetujuan Manajer Operasional.',
      tool_output: null,
      draft_id: draftId,
      replay_mode: replayMode,
      timestamp: `${baseTs}7Z`,
    },
  ];
}

function jsonResponse(body: unknown, status: number = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

interface CommandMockState {
  branches: BranchSummary[];
  hitlQueue: HitlDraftResponse[];
  sessionActive: boolean;
  hitlQueueErrorStatus?: number;
  whatIfResponse?: () => Response;
  approveResponse?: (draftId: string) => Response;
  resetResponse?: () => Response;
  calls: {
    branches: number;
    hitlQueue: number;
    whatIf: Array<{ body: unknown; token: string | null }>;
    approve: Array<{ draftId: string; token: string | null }>;
    reset: Array<{ token: string | null }>;
  };
}

function createCommandFetchMock(initial?: Partial<CommandMockState>) {
  const state: CommandMockState = {
    branches: makeBranches(false),
    hitlQueue: [],
    sessionActive: false,
    calls: {
      branches: 0,
      hitlQueue: 0,
      whatIf: [],
      approve: [],
      reset: [],
    },
    ...initial,
  };

  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? 'GET').toUpperCase();
    const headers = new Headers(init?.headers);
    const token = headers.get('X-Demo-Session');

    if (url.endsWith('/api/health')) {
      return Promise.resolve(jsonResponse({ status: 'ok', database: 'connected' }));
    }

    if (url.endsWith('/api/branches')) {
      state.calls.branches += 1;
      return Promise.resolve(jsonResponse(state.branches));
    }

    if (url.endsWith('/api/demo/activate') && method === 'POST') {
      state.sessionActive = true;
      return Promise.resolve(
        jsonResponse({
          session_token: 'demo-token-e1s4b',
          role_default: 'MANAGER',
          demo_credentials_note: 'Akun demo: demo-manager@derwigo.id',
          status: {
            session_active: true,
            session_runs_used: 0,
            session_runs_limit: 5,
            daily_runs_used: 0,
            daily_runs_limit: 40,
            cooldown_remaining_seconds: 0,
            replay_mode: false,
          },
        }),
      );
    }

    if (url.endsWith('/api/demo/status')) {
      return Promise.resolve(
        jsonResponse({
          session_active: state.sessionActive,
          session_runs_used: 0,
          session_runs_limit: 5,
          daily_runs_used: 0,
          daily_runs_limit: 40,
          cooldown_remaining_seconds: 0,
          replay_mode: false,
        }),
      );
    }

    if (url.includes('/api/hitl/queue')) {
      state.calls.hitlQueue += 1;
      if (state.hitlQueueErrorStatus) {
        return Promise.resolve(
          jsonResponse(
            { code: 'DATABASE_UNAVAILABLE', message: 'Antrean HITL gagal dimuat dari database.' },
            state.hitlQueueErrorStatus,
          ),
        );
      }
      return Promise.resolve(jsonResponse(state.hitlQueue));
    }

    if (url.endsWith('/api/agent/what-if') && method === 'POST') {
      const parsedBody = init?.body ? JSON.parse(String(init.body)) : null;
      state.calls.whatIf.push({ body: parsedBody, token });
      if (state.whatIfResponse) {
        return Promise.resolve(state.whatIfResponse());
      }
      return Promise.resolve(
        jsonResponse({
          run_id: 'run-101',
          stream_url: '/api/agent/runs/run-101/stream',
          mode: 'REPLAY_MODE',
          checkpoint_step: 0,
        }),
      );
    }

    const approveMatch = url.match(/\/api\/hitl\/([^/]+)\/approve$/);
    if (approveMatch && method === 'POST') {
      const draftId = approveMatch[1];
      state.calls.approve.push({ draftId, token });
      if (state.approveResponse) {
        return Promise.resolve(state.approveResponse(draftId));
      }

      const target = state.hitlQueue.find((d) => d.draft_id === draftId) ?? makeHitlDraft({ draft_id: draftId });
      const approvedDraft: HitlDraftResponse = {
        ...target,
        status: 'APPROVED',
        badges: target.badges.filter((b) => b !== 'PENDING_APPROVAL'),
      };
      state.hitlQueue = state.hitlQueue.map((d) => (d.draft_id === draftId ? approvedDraft : d));
      state.branches = makeBranches(true);

      return Promise.resolve(
        jsonResponse({
          draft: approvedDraft,
          audit_log_id: 'aud-9001',
          message: 'Draf HITL disahkan. Tiket transfer FEFO dan PO pemasok telah dicatat secara atomik.',
          transfer_ticket_id: 'trf-9001',
          purchase_order_id: 'po-9001',
          idempotency_key: 'idem-9001',
          duplicate_prevented: false,
        }),
      );
    }

    if (url.endsWith('/api/demo/reset') && method === 'POST') {
      state.calls.reset.push({ token });
      if (state.resetResponse) {
        return Promise.resolve(state.resetResponse());
      }
      state.hitlQueue = [];
      state.branches = makeBranches(false);
      return Promise.resolve(
        jsonResponse({
          message: 'Data simulasi berhasil direset ke baseline awal.',
          reset_at: '2026-12-29T07:30:00Z',
          counts: {
            branches: 3,
            ingredients: 6,
            suppliers: 3,
            batches: 9,
            sales_logs: 5,
            hitl_queue: 0,
            transfer_tickets: 0,
            purchase_orders: 0,
            audit_logs: 0,
          },
        }),
      );
    }

    return Promise.resolve(jsonResponse({ code: 'NOT_FOUND', message: 'Not found' }, 404));
  });

  return { fetchMock, state };
}

beforeEach(() => {
  window.sessionStorage.clear();
  window.history.pushState({}, '', '/');
  MockEventSource.reset();
  vi.stubGlobal('EventSource', MockEventSource as unknown as typeof EventSource);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('Issue #15 (E1-S4b) Layar Komando Terpadu (/), SSE Thought Trace, HITL, & Reset', () => {
  it('Invariant #1: maps branch health badges dynamically, renders WASTE_RISK_WARNING with .badge-waste, avoids duplicate PENDING_APPROVAL, and ships zero Epik 2 dead buttons', async () => {
    const pendingDraft = makeHitlDraft();
    const { fetchMock } = createCommandFetchMock({
      branches: makeBranches(false),
      hitlQueue: [pendingDraft],
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText('CRITICAL')).toBeInTheDocument();
    });

    const criticalBadge = screen.getByText('CRITICAL');
    expect(criticalBadge).toHaveClass('badge-override');
    expect(criticalBadge).not.toHaveClass('badge-safe');

    const branchExpiringBadges = screen.getAllByText('EXPIRING_SOON');
    expect(branchExpiringBadges[0]).toHaveClass('badge-expiring');

    expect(screen.getByText('SAFE')).toHaveClass('badge-safe');

    const hitlRegion = screen.getByRole('region', { name: /antrean keputusan hitl/i });
    expect(within(hitlRegion).getAllByText('PENDING_APPROVAL')).toHaveLength(1);
    expect(within(hitlRegion).getByText('WASTE_RISK_WARNING')).toHaveClass('badge-waste');

    // Scope Lock 3A: Edit & Approve and Reject must not exist in Epik 1.
    expect(screen.queryByRole('button', { name: /edit & approve/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /reject|tolak/i })).not.toBeInTheDocument();
  });

  it('Invariant #2: locks What-If presets, Reset, and Approve in Read-Only Preview and Kepala Dapur modes', async () => {
    const user = userEvent.setup();
    const pendingDraft = makeHitlDraft();
    const { fetchMock } = createCommandFetchMock({
      hitlQueue: [pendingDraft],
      sessionActive: false,
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /sahkan keputusan \(approve\)/i })).toBeInTheDocument();
    });

    expect(screen.getByRole('button', { name: /jalankan simulasi lonjakan/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /simulasi penyelamatan fefo/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /simulasi jebakan moq/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /reset data simulasi/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /sahkan keputusan \(approve\)/i })).toBeDisabled();

    // Activate demo, switch to Kepala Dapur, then navigate back to / to verify role lock.
    await user.click(screen.getAllByRole('button', { name: /aktifkan sesi demo \(1-klik\)/i })[0]);
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /sahkan keputusan \(approve\)/i })).toBeEnabled();
    });

    await user.selectOptions(screen.getByLabelText(/role switcher/i), 'KITCHEN:CBG-B');
    await user.click(screen.getByRole('link', { name: /komando/i }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /jalankan simulasi lonjakan/i })).toBeDisabled();
    });
    expect(screen.getByRole('button', { name: /simulasi penyelamatan fefo/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /simulasi jebakan moq/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /reset data simulasi/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /sahkan keputusan \(approve\)/i })).toBeDisabled();
  });

  it('guards Reset behind an accessible confirmation dialog supporting Escape close, focus return, and confirmed POST /api/demo/reset', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-e1s4b');
    const { fetchMock, state } = createCommandFetchMock({
      sessionActive: true,
      hitlQueue: [makeHitlDraft()],
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    const resetTrigger = await screen.findByRole('button', { name: /reset data simulasi/i });
    await waitFor(() => expect(resetTrigger).toBeEnabled());

    await user.click(resetTrigger);

    const dialog = screen.getByRole('dialog');
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    expect(state.calls.reset).toHaveLength(0);

    // Pressing Escape must close dialog without mutating data and return focus to trigger.
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(state.calls.reset).toHaveLength(0);
    expect(resetTrigger).toHaveFocus();

    await user.click(resetTrigger);
    const confirmBtn = within(screen.getByRole('dialog')).getByRole('button', {
      name: /ya, reset semua data/i,
    });
    const branchCallsBefore = state.calls.branches;
    await user.click(confirmBtn);

    await waitFor(() => {
      expect(state.calls.reset).toHaveLength(1);
    });
    expect(state.calls.reset[0].token).toBe('demo-token-e1s4b');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    await waitFor(() => {
      expect(state.calls.branches).toBeGreaterThan(branchCallsBefore);
      expect(screen.getByText(/belum ada draf keputusan hitl/i)).toBeInTheDocument();
    });
  });

  it('streams 5 official SSE steps, highlights new HITL draft, approves atomically with PR #14 IDs, keeps card visible across tab switch, and refreshes branches', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-e1s4b');
    const newDraft = makeHitlDraft({ draft_id: 'draft-101' });
    const { fetchMock, state } = createCommandFetchMock({
      sessionActive: true,
      hitlQueue: [],
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    const spikeBtn = await screen.findByRole('button', { name: /jalankan simulasi lonjakan/i });
    await waitFor(() => expect(spikeBtn).toBeEnabled());

    await user.click(spikeBtn);

    await waitFor(() => {
      expect(state.calls.whatIf).toHaveLength(1);
      expect(MockEventSource.instances).toHaveLength(1);
    });

    expect(state.calls.whatIf[0].token).toBe('demo-token-e1s4b');
    expect(state.calls.whatIf[0].body).toMatchObject({ scenario_code: 'DEMAND_SPIKE_DELAY' });

    const es = MockEventSource.instances[0];
    expect(es.url).toBe('http://localhost:8000/api/agent/runs/run-101/stream');

    // Preset and Reset buttons remain locked while SSE stream is active.
    expect(screen.getByRole('button', { name: /simulasi penyelamatan fefo/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /reset data simulasi/i })).toBeDisabled();

    // Queue now contains the newly staged draft once step 5 emits INTERRUPTED_HITL.
    state.hitlQueue = [newDraft];
    act(() => {
      for (const evt of makeFiveTraceEvents('draft-101', true)) {
        es.emitEvent(evt);
      }
    });

    expect(es.close).toHaveBeenCalledTimes(1);

    await waitFor(() => {
      expect(screen.getByText(/audit_inventory_and_pos/i)).toBeInTheDocument();
      expect(screen.getByText(/stage_operational_drafts/i)).toBeInTheDocument();
      expect(screen.getByText('REPLAY_MODE')).toBeInTheDocument();
      expect(screen.getByText(/BATCH-B-SLM-01/i)).toBeInTheDocument();
      expect(screen.getByText(/PT Pangan Cepat Jakarta/i)).toBeInTheDocument();
    });

    // Switch to Menunggu tab first, then approve to confirm auto-switch to Semua keeps card visible.
    await user.click(screen.getByRole('tab', { name: /menunggu \(1\)/i }));
    const branchCallsBeforeApprove = state.calls.branches;

    await user.click(screen.getByRole('button', { name: /sahkan keputusan \(approve\)/i }));

    await waitFor(() => {
      expect(state.calls.approve).toHaveLength(1);
    });
    expect(state.calls.approve[0]).toEqual({
      draftId: 'draft-101',
      token: 'demo-token-e1s4b',
    });

    const hitlRegion = screen.getByRole('region', { name: /antrean keputusan hitl/i });
    await waitFor(() => {
      expect(within(hitlRegion).getByText('APPROVED')).toBeInTheDocument();
      expect(within(hitlRegion).queryByText('PENDING_APPROVAL')).not.toBeInTheDocument();
      expect(within(hitlRegion).getByText(/trf-9001/i)).toBeInTheDocument();
      expect(within(hitlRegion).getByText(/po-9001/i)).toBeInTheDocument();
      expect(within(hitlRegion).getByText(/aud-9001/i)).toBeInTheDocument();
    });

    expect(screen.getByRole('tab', { name: /semua \(1\)/i })).toHaveAttribute('aria-selected', 'true');
    expect(state.calls.branches).toBeGreaterThan(branchCallsBeforeApprove);
  });

  it('filters HITL queue tabs purely client-side with accurate counters and zero extra API fetches', async () => {
    const user = userEvent.setup();
    const pendingDraft = makeHitlDraft({
      draft_id: 'draft-pending',
      ingredient_name: 'Fillet Salmon Segar',
      status: 'PENDING_APPROVAL',
    });
    const approvedDraft = makeHitlDraft({
      draft_id: 'draft-approved',
      ingredient_name: 'Dada Ayam Segar',
      status: 'APPROVED',
      badges: [],
    });

    const { fetchMock, state } = createCommandFetchMock({
      hitlQueue: [pendingDraft, approvedDraft],
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: /semua \(2\)/i })).toBeInTheDocument();
      expect(screen.getByRole('tab', { name: /menunggu \(1\)/i })).toBeInTheDocument();
      expect(screen.getByRole('tab', { name: /disetujui \(1\)/i })).toBeInTheDocument();
    });

    const fetchCountAfterMount = state.calls.hitlQueue;

    await user.click(screen.getByRole('tab', { name: /disetujui \(1\)/i }));
    const hitlRegion = screen.getByRole('region', { name: /antrean keputusan hitl/i });
    expect(within(hitlRegion).getByText(/Dada Ayam Segar/i)).toBeInTheDocument();
    expect(within(hitlRegion).queryByText(/Fillet Salmon Segar/i)).not.toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: /menunggu \(1\)/i }));
    expect(within(hitlRegion).getByText(/Fillet Salmon Segar/i)).toBeInTheDocument();
    expect(within(hitlRegion).queryByText(/Dada Ayam Segar/i)).not.toBeInTheDocument();

    expect(state.calls.hitlQueue).toBe(fetchCountAfterMount);
  });

  it('handles 401/409/503 API errors, SSE malformed JSON / FAILED events, HITL retry, and EventSource unmount cleanup safely', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-e1s4b');

    // Part A: HITL queue error -> Muat Ulang Antrean recovery
    const { fetchMock, state } = createCommandFetchMock({
      sessionActive: true,
      hitlQueueErrorStatus: 503,
    });
    vi.stubGlobal('fetch', fetchMock);

    const { unmount } = render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /muat ulang antrean/i })).toBeInTheDocument();
    });

    state.hitlQueueErrorStatus = undefined;
    state.hitlQueue = [makeHitlDraft({ draft_id: 'draft-err' })];
    await user.click(screen.getByRole('button', { name: /muat ulang antrean/i }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /sahkan keputusan \(approve\)/i })).toBeEnabled();
    });

    // Part B: 409 conflict on Approve triggers friendly alert and resyncs queue
    state.approveResponse = () =>
      jsonResponse({ code: 'INVALID_STATUS', message: 'Draf ini sudah diproses sebelumnya.' }, 409);
    const queueCallsBeforeConflict = state.calls.hitlQueue;

    await user.click(screen.getByRole('button', { name: /sahkan keputusan \(approve\)/i }));
    await waitFor(() => {
      expect(screen.getByText(/sudah diproses sebelumnya/i)).toBeInTheDocument();
      expect(state.calls.hitlQueue).toBeGreaterThan(queueCallsBeforeConflict);
    });

    // Part C: 401 on What-If shows re-activate Demo guidance without leaking into Reset modal
    state.whatIfResponse = () =>
      jsonResponse({ code: 'SESSION_REQUIRED', message: 'Sesi demo tidak valid atau kedaluwarsa.' }, 401);
    await user.click(screen.getByRole('button', { name: /simulasi jebakan moq/i }));
    await waitFor(() => {
      expect(screen.getByText(/aktifkan ulang sesi demo/i)).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /reset data simulasi/i }));
    const resetDialog = screen.getByRole('dialog');
    expect(within(resetDialog).queryByRole('alert')).not.toBeInTheDocument();
    await user.keyboard('{Escape}');

    // Part D: Malformed SSE JSON, FAILED event, and network onerror unlock controls safely
    state.whatIfResponse = undefined;
    await user.click(screen.getByRole('button', { name: /simulasi penyelamatan fefo/i }));
    await waitFor(() => expect(MockEventSource.instances.length).toBeGreaterThan(0));

    const brokenStream = MockEventSource.instances[MockEventSource.instances.length - 1];
    act(() => {
      brokenStream.emitData('{not-valid-json');
    });

    await waitFor(() => {
      expect(brokenStream.close).toHaveBeenCalled();
      expect(screen.getByRole('button', { name: /simulasi penyelamatan fefo/i })).toBeEnabled();
    });

    await user.click(screen.getByRole('button', { name: /simulasi penyelamatan fefo/i }));
    const failedStream = MockEventSource.instances[MockEventSource.instances.length - 1];
    act(() => {
      failedStream.emitEvent({
        run_id: 'run-101',
        step_index: 2,
        tool_name: 'evaluate_internal_transfer',
        status: 'FAILED',
        summary: 'Eksekusi tool transfer gagal karena koneksi database terputus.',
        tool_output: null,
        draft_id: null,
        replay_mode: false,
        timestamp: '2026-12-29T07:21:03Z',
      });
    });

    await waitFor(() => {
      expect(failedStream.close).toHaveBeenCalled();
      const traceRegion = screen.getByRole('region', { name: /jejak penalaran agen ai/i });
      expect(within(traceRegion).getByRole('alert')).toHaveTextContent(
        /eksekusi tool transfer gagal/i,
      );
      expect(screen.getByRole('button', { name: /simulasi penyelamatan fefo/i })).toBeEnabled();
    });

    await user.click(screen.getByRole('button', { name: /simulasi jebakan moq/i }));
    const errorStream = MockEventSource.instances[MockEventSource.instances.length - 1];
    act(() => {
      errorStream.emitError();
    });

    await waitFor(() => {
      expect(errorStream.close).toHaveBeenCalled();
      expect(screen.getByText(/aliran sse penalaran agen terputus/i)).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /simulasi jebakan moq/i })).toBeEnabled();
    });

    // Part E: Unmounting mid-stream closes active EventSource cleanly
    await user.click(screen.getByRole('button', { name: /jalankan simulasi lonjakan/i }));
    await waitFor(() => expect(MockEventSource.instances.length).toBeGreaterThan(3));
    const activeStream = MockEventSource.instances[MockEventSource.instances.length - 1];

    unmount();
    expect(activeStream.close).toHaveBeenCalled();
  });
});
