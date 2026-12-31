import { vi } from 'vitest';

import type {
  AgentTraceEvent,
  BranchSummary,
  DemoStatusResponse,
  HitlDraftResponse,
} from '../../types/api';

export interface MockSupplierItem {
  id: string;
  name: string;
  tier: 'PRIMARY' | 'BACKUP' | 'EMERGENCY';
  ingredient_id: string | null;
  unit_price_idr: number;
  price_multiplier: number;
  moq_qty: number;
  lead_time_hours: number;
  is_mock_api: boolean;
  created_at: string;
}

export class MockEventSource {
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

export function makeBranches(allSafe: boolean = false): BranchSummary[] {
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

export function makeSuppliers(): MockSupplierItem[] {
  return [
    {
      id: 'SUP-PRIMARY',
      name: 'CV Segar Nusantara',
      tier: 'PRIMARY',
      ingredient_id: null,
      unit_price_idr: 185000,
      price_multiplier: 1.0,
      moq_qty: 10,
      lead_time_hours: 24,
      is_mock_api: true,
      created_at: '2026-12-29T07:00:00Z',
    },
    {
      id: 'SUP-BACKUP',
      name: 'PT Pangan Cepat Jakarta',
      tier: 'BACKUP',
      ingredient_id: null,
      unit_price_idr: 218300,
      price_multiplier: 1.18,
      moq_qty: 5,
      lead_time_hours: 12,
      is_mock_api: true,
      created_at: '2026-12-29T07:00:00Z',
    },
    {
      id: 'SUP-EMERGENCY',
      name: 'UD Express Dapur 24J',
      tier: 'EMERGENCY',
      ingredient_id: null,
      unit_price_idr: 249750,
      price_multiplier: 1.35,
      moq_qty: 0,
      lead_time_hours: 4,
      is_mock_api: true,
      created_at: '2026-12-29T07:00:00Z',
    },
  ];
}

export function makeHitlDraft(overrides: Partial<HitlDraftResponse> = {}): HitlDraftResponse {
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

export function makeFiveTraceEvents(
  draftId: string,
  replayMode: boolean = false,
  runId: string = 'run-101',
): AgentTraceEvent[] {
  const baseTs = '2026-12-29T07:21:0';
  return [
    {
      run_id: runId,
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
      run_id: runId,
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
      run_id: runId,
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
      run_id: runId,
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
      run_id: runId,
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

export function jsonResponse(body: unknown, status: number = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

export interface CommandMockState {
  branches: BranchSummary[];
  hitlQueue: HitlDraftResponse[];
  suppliers: MockSupplierItem[];
  sessionActive: boolean;
  demoStatus?: Partial<DemoStatusResponse>;
  demoStatusResponse?: (token: string | null) => Response;
  hitlQueueErrorStatus?: number;
  suppliersResponse?: (ingredientId: string | null) => Response;
  whatIfResponse?: () => Response;
  approveResponse?: (draftId: string) => Response;
  replanResponse?: (draftId: string) => Response;
  editApproveResponse?: (draftId: string, body: Record<string, unknown>) => Response;
  rejectResponse?: (draftId: string, body: Record<string, unknown>) => Response;
  agentRunStatusResponse?: (runId: string) => Response;
  retryRunResponse?: (runId: string) => Response;
  resetResponse?: () => Response;
  calls: {
    branches: number;
    demoStatus: number;
    hitlQueue: number;
    suppliers: Array<{ ingredientId: string | null }>;
    whatIf: Array<{ body: unknown; token: string | null }>;
    approve: Array<{ draftId: string; token: string | null }>;
    replan: Array<{ draftId: string; token: string | null }>;
    editApprove: Array<{ draftId: string; body: Record<string, unknown>; token: string | null }>;
    reject: Array<{ draftId: string; body: Record<string, unknown>; token: string | null }>;
    agentRunStatus: Array<{ runId: string }>;
    retryRun: Array<{ runId: string; token: string | null }>;
    reset: Array<{ token: string | null }>;
  };
}

export function createCommandFetchMock(initial?: Partial<CommandMockState>) {
  const state: CommandMockState = {
    branches: makeBranches(false),
    hitlQueue: [],
    suppliers: makeSuppliers(),
    sessionActive: false,
    calls: {
      branches: 0,
      demoStatus: 0,
      hitlQueue: 0,
      suppliers: [],
      whatIf: [],
      approve: [],
      replan: [],
      editApprove: [],
      reject: [],
      agentRunStatus: [],
      retryRun: [],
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

    if (url.includes('/api/suppliers') && method === 'GET') {
      const parsedUrl = new URL(url, 'http://localhost:8000');
      const ingredientId = parsedUrl.searchParams.get('ingredient_id');
      state.calls.suppliers.push({ ingredientId });
      if (state.suppliersResponse) {
        return Promise.resolve(state.suppliersResponse(ingredientId));
      }
      return Promise.resolve(jsonResponse(state.suppliers));
    }

    if (url.endsWith('/api/demo/activate') && method === 'POST') {
      state.sessionActive = true;
      return Promise.resolve(
        jsonResponse({
          session_token: 'demo-token-e2s1b',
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
      state.calls.demoStatus += 1;
      if (state.demoStatusResponse) {
        return Promise.resolve(state.demoStatusResponse(token));
      }
      return Promise.resolve(
        jsonResponse({
          session_active: state.sessionActive,
          session_runs_used: 0,
          session_runs_limit: 5,
          daily_runs_used: 0,
          daily_runs_limit: 40,
          cooldown_remaining_seconds: 0,
          replay_mode: false,
          ...(state.demoStatus ?? {}),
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

    const runRetryMatch = url.match(/\/api\/agent\/runs\/([^/]+)\/retry$/);
    if (runRetryMatch && method === 'POST') {
      const runId = runRetryMatch[1];
      state.calls.retryRun.push({ runId, token });
      if (state.retryRunResponse) {
        return Promise.resolve(state.retryRunResponse(runId));
      }
      return Promise.resolve(
        jsonResponse(
          {
            run_id: runId,
            stream_url: `/api/agent/runs/${runId}/stream`,
            mode: 'REPLAY_MODE',
            checkpoint_step: 2,
          },
          202,
        ),
      );
    }

    const runStatusMatch = url.match(/\/api\/agent\/runs\/([^/]+)$/);
    if (runStatusMatch && method === 'GET') {
      const runId = runStatusMatch[1];
      state.calls.agentRunStatus.push({ runId });
      if (state.agentRunStatusResponse) {
        return Promise.resolve(state.agentRunStatusResponse(runId));
      }
      return Promise.resolve(jsonResponse({ code: 'NOT_FOUND', message: 'Run tidak ditemukan.' }, 404));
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

    const replanMatch = url.match(/\/api\/hitl\/([^/]+)\/replan$/);
    if (replanMatch && method === 'POST') {
      const draftId = replanMatch[1];
      state.calls.replan.push({ draftId, token });
      if (state.replanResponse) {
        return Promise.resolve(state.replanResponse(draftId));
      }
      return Promise.resolve(
        jsonResponse(
          {
            run_id: 'run-replan-stale',
            stream_url: '/api/agent/runs/run-replan-stale/stream',
            mode: 'REPLAY_MODE',
            checkpoint_step: 0,
          },
          202,
        ),
      );
    }

    const editApproveMatch = url.match(/\/api\/hitl\/([^/]+)\/edit-approve$/);
    if (editApproveMatch && method === 'POST') {
      const draftId = editApproveMatch[1];
      const parsedBody = (init?.body ? JSON.parse(String(init.body)) : {}) as Record<string, unknown>;
      state.calls.editApprove.push({ draftId, body: parsedBody, token });
      if (state.editApproveResponse) {
        return Promise.resolve(state.editApproveResponse(draftId, parsedBody));
      }
      const target = state.hitlQueue.find((d) => d.draft_id === draftId) ?? makeHitlDraft({ draft_id: draftId });
      const nextStatus = parsedBody.confirm_override ? 'MANUAL_OVERRIDE' : 'APPROVED';
      const updatedDraft: HitlDraftResponse = {
        ...target,
        status: nextStatus,
        proposed_transfer_qty: Number(parsedBody.proposed_transfer_qty ?? target.proposed_transfer_qty),
        proposed_po_qty: Number(parsedBody.proposed_po_qty ?? target.proposed_po_qty),
        proposed_supplier_id:
          (parsedBody.proposed_supplier_id as string | null | undefined) ?? target.proposed_supplier_id,
        badges: target.badges.filter((b) => b !== 'PENDING_APPROVAL'),
      };
      state.hitlQueue = state.hitlQueue.map((d) => (d.draft_id === draftId ? updatedDraft : d));
      state.branches = makeBranches(true);
      return Promise.resolve(
        jsonResponse({
          draft: updatedDraft,
          audit_log_id: 'aud-edit-1',
          message:
            nextStatus === 'MANUAL_OVERRIDE'
              ? 'Draf keputusan HITL disetujui dengan MANUAL_OVERRIDE dan tercatat di Audit Log.'
              : 'Draf keputusan HITL disetujui dengan angka ubahan Manajer.',
          transfer_ticket_id: updatedDraft.proposed_transfer_qty > 0 ? 'trf-edit-1' : null,
          purchase_order_id: updatedDraft.proposed_po_qty > 0 ? 'po-edit-1' : null,
          idempotency_key: updatedDraft.proposed_po_qty > 0 ? 'idem-edit-1' : null,
          duplicate_prevented: false,
        }),
      );
    }

    const rejectMatch = url.match(/\/api\/hitl\/([^/]+)\/reject$/);
    if (rejectMatch && method === 'POST') {
      const draftId = rejectMatch[1];
      const parsedBody = (init?.body ? JSON.parse(String(init.body)) : {}) as Record<string, unknown>;
      state.calls.reject.push({ draftId, body: parsedBody, token });
      if (state.rejectResponse) {
        return Promise.resolve(state.rejectResponse(draftId, parsedBody));
      }
      const target = state.hitlQueue.find((d) => d.draft_id === draftId) ?? makeHitlDraft({ draft_id: draftId });
      const closedDraft: HitlDraftResponse = {
        ...target,
        status: 'REJECTED',
        reject_count: target.reject_count + 1,
        badges: ['REJECTED'],
      };
      state.hitlQueue = state.hitlQueue.map((d) => (d.draft_id === draftId ? closedDraft : d));
      return Promise.resolve(
        jsonResponse({
          draft: closedDraft,
          audit_log_id: 'aud-rej-1',
          reject_count: closedDraft.reject_count,
          manual_adjustment_required: false,
          replan_run_id: 'run-replan-1',
          stream_url: '/api/agent/runs/run-replan-1/stream',
          mode: 'REPLAY_MODE',
          message: 'Draf ditolak dan agen memulai perhitungan ulang.',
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
