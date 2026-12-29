import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { isMockApiEnabled } from '../lib/api';
import CommandCenterPage from '../pages/CommandCenterPage';
import type {
  AgentTraceEvent,
  BranchSummary,
  HitlDraft,
  Ingredient,
  Supplier,
} from '../types/api';

const BASE_URL = 'http://localhost:8000';
const RUN_ID = '11111111-1111-1111-1111-111111111111';
const DRAFT_ID = '22222222-2222-2222-2222-222222222222';

const FIXTURE_BRANCHES: BranchSummary[] = [
  {
    id: 'cabang-a',
    code: 'CBG-A',
    name: 'Dapur Pusat Kemang',
    location: 'Jakarta Selatan',
    transfer_cost_base_idr: 25000,
    health_status: 'CRITICAL',
    expiring_batch_count: 1,
    critical_ingredient_count: 2,
  },
  {
    id: 'cabang-b',
    code: 'CBG-B',
    name: 'Dapur Cabang Menteng',
    location: 'Jakarta Pusat',
    transfer_cost_base_idr: 20000,
    health_status: 'EXPIRING_SOON',
    expiring_batch_count: 2,
    critical_ingredient_count: 0,
  },
  {
    id: 'cabang-c',
    code: 'CBG-C',
    name: 'Dapur Cabang Bintaro',
    location: 'Tangerang Selatan',
    transfer_cost_base_idr: 30000,
    health_status: 'SAFE',
    expiring_batch_count: 0,
    critical_ingredient_count: 0,
  },
];

const FIXTURE_INGREDIENTS: Ingredient[] = [
  {
    id: 'salmon-segar',
    sku: 'BHM-01',
    name: 'Fillet Salmon Segar',
    unit: 'kg',
    default_shelf_life_hours: 72,
    safety_stock_qty: 5,
    unit_cost_idr: 185000,
  },
];

const FIXTURE_SUPPLIERS: Supplier[] = [
  {
    id: 'sup-cadangan',
    name: 'PT Bahari Cepat',
    tier: 'BACKUP',
    ingredient_id: 'salmon-segar',
    unit_price_idr: 195000,
    moq_qty: 10,
    lead_time_hours: 4,
    is_mock_api: true,
  },
];

const FIXTURE_DRAFT: HitlDraft = {
  draft_id: DRAFT_ID,
  run_id: RUN_ID,
  status: 'PENDING_APPROVAL',
  snapshot_timestamp: '2026-12-30T00:05:00Z',
  target_branch_id: 'cabang-a',
  source_branch_id: 'cabang-b',
  locked_batch_id: 'BCH-SLM-001',
  ingredient_id: 'salmon-segar',
  net_deficit_qty: 8,
  proposed_transfer_qty: 4,
  estimated_transfer_cost_idr: 25000,
  saved_waste_value_idr: 740000,
  proposed_supplier_id: 'sup-cadangan',
  proposed_po_qty: 10,
  estimated_po_cost_idr: 1950000,
  waste_risk_warning: true,
  reject_count: 0,
  badges: ['PENDING_APPROVAL', 'WASTE_RISK_WARNING'],
  reasoning_summary: 'Prioritaskan transfer FEFO 4 kg dari Menteng lalu PO darurat minimum 10 kg.',
};

const FIVE_STEP_EVENTS: AgentTraceEvent[] = [
  {
    run_id: RUN_ID,
    step_index: 1,
    tool_name: 'audit_inventory_and_pos',
    status: 'COMPLETED',
    summary: 'Burn rate Kemang melonjak 2x lipat.',
    timestamp: '2026-12-30T00:04:01Z',
  },
  {
    run_id: RUN_ID,
    step_index: 2,
    tool_name: 'evaluate_internal_transfer',
    status: 'COMPLETED',
    summary: 'Ditemukan surplus FEFO 4 kg di Menteng.',
    timestamp: '2026-12-30T00:04:02Z',
  },
  {
    run_id: RUN_ID,
    step_index: 3,
    tool_name: 'compare_supplier_catalog',
    status: 'COMPLETED',
    summary: 'Pemasok cadangan PT Bahari Cepat tersedia.',
    timestamp: '2026-12-30T00:04:03Z',
  },
  {
    run_id: RUN_ID,
    step_index: 4,
    tool_name: 'calculate_shelf_life_procurement',
    status: 'COMPLETED',
    summary: 'MOQ 10 kg memicu WASTE_RISK_WARNING.',
    timestamp: '2026-12-30T00:04:04Z',
  },
  {
    run_id: RUN_ID,
    step_index: 5,
    tool_name: 'stage_operational_drafts',
    status: 'INTERRUPTED_HITL',
    summary: 'Draf siap ditinjau Manajer Operasional.',
    draft_id: DRAFT_ID,
    timestamp: '2026-12-30T00:04:05Z',
  },
];

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function sseResponse(events: AgentTraceEvent[]): Response {
  const encoder = new TextEncoder();
  const payload = events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join('');
  return new Response(
    new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(encoder.encode(payload));
        controller.close();
      },
    }),
    { status: 200, headers: { 'Content-Type': 'text/event-stream' } },
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe('isMockApiEnabled fail-closed guard (Issue #16)', () => {
  it('enables mock adapter only in DEV mode with explicit true flag', () => {
    expect(isMockApiEnabled(false, 'true')).toBe(false);
    expect(isMockApiEnabled(true, 'false')).toBe(false);
    expect(isMockApiEnabled(true, '')).toBe(false);
    expect(isMockApiEnabled(true, 'true')).toBe(true);
  });
});

describe('CommandCenterPage — Layar Komando Terpadu (Issue #16 / E1-S4)', () => {
  it('locks all mutation buttons in read-only preview and sends zero mutation requests', async () => {
    const fetchMock = vi.fn((url: string, _init?: RequestInit) => {
      if (url.endsWith('/api/branches')) return Promise.resolve(jsonResponse(FIXTURE_BRANCHES));
      if (url.endsWith('/api/ingredients')) return Promise.resolve(jsonResponse(FIXTURE_INGREDIENTS));
      if (url.endsWith('/api/suppliers')) return Promise.resolve(jsonResponse(FIXTURE_SUPPLIERS));
      if (url.endsWith('/api/hitl/queue')) return Promise.resolve(jsonResponse([FIXTURE_DRAFT]));
      return Promise.resolve(jsonResponse({}, 404));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<CommandCenterPage baseUrl={BASE_URL} demoSessionActive={false} />);

    await waitFor(() => {
      expect(screen.getAllByText('Dapur Pusat Kemang').length).toBeGreaterThanOrEqual(1);
    });

    const branchSection = screen.getByLabelText('Kesehatan Stok Cabang');
    expect(within(branchSection).getByText('Dapur Cabang Menteng')).toBeInTheDocument();
    expect(within(branchSection).getByText('Dapur Cabang Bintaro')).toBeInTheDocument();
    expect(screen.getByText(/aktifkan sesi demo/i)).toBeInTheDocument();

    expect(
      screen.getByRole('button', { name: /lonjakan permintaan/i }),
    ).toBeDisabled();
    expect(
      screen.getByRole('button', { name: /penyelamatan surplus/i }),
    ).toBeDisabled();
    expect(
      screen.getByRole('button', { name: /jebakan moq/i }),
    ).toBeDisabled();
    expect(
      screen.getByRole('button', { name: /reset data simulasi/i }),
    ).toBeDisabled();
    expect(screen.getByRole('button', { name: /^approve$/i })).toBeDisabled();

    const mutatingCalls = fetchMock.mock.calls.filter((call) => {
      const method = call[1]?.method ?? 'GET';
      return method !== 'GET';
    });
    expect(mutatingCalls).toHaveLength(0);
  });

  it('shows concrete empty HITL copy and falls back to ID slugs when master lookup fails', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) => {
        if (url.endsWith('/api/branches')) return Promise.resolve(jsonResponse(FIXTURE_BRANCHES));
        if (url.endsWith('/api/ingredients')) {
          return Promise.resolve(jsonResponse({ code: 'ERR', message: 'fail' }, 500));
        }
        if (url.endsWith('/api/suppliers')) {
          return Promise.resolve(jsonResponse({ code: 'ERR', message: 'fail' }, 500));
        }
        if (url.endsWith('/api/hitl/queue')) return Promise.resolve(jsonResponse([]));
        return Promise.resolve(jsonResponse({}, 404));
      }),
    );

    const { rerender } = render(
      <CommandCenterPage baseUrl={BASE_URL} demoSessionActive={true} />,
    );

    await waitFor(() => {
      expect(
        screen.getByText(/belum ada rekomendasi yang menunggu keputusan/i),
      ).toBeInTheDocument();
    });

    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) => {
        if (url.endsWith('/api/branches')) return Promise.resolve(jsonResponse(FIXTURE_BRANCHES));
        if (url.endsWith('/api/ingredients')) {
          return Promise.resolve(jsonResponse({ code: 'ERR', message: 'fail' }, 500));
        }
        if (url.endsWith('/api/suppliers')) {
          return Promise.resolve(jsonResponse({ code: 'ERR', message: 'fail' }, 500));
        }
        if (url.endsWith('/api/hitl/queue')) return Promise.resolve(jsonResponse([FIXTURE_DRAFT]));
        return Promise.resolve(jsonResponse({}, 404));
      }),
    );

    rerender(
      <CommandCenterPage
        key="fallback-check"
        baseUrl={BASE_URL}
        demoSessionActive={true}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText(/salmon-segar/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/sup-cadangan/i)).toBeInTheDocument();
  });

  it('streams 5 tool steps on What-If click and pauses strictly at PENDING_APPROVAL', async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url.endsWith('/api/branches')) return Promise.resolve(jsonResponse(FIXTURE_BRANCHES));
      if (url.endsWith('/api/ingredients')) return Promise.resolve(jsonResponse(FIXTURE_INGREDIENTS));
      if (url.endsWith('/api/suppliers')) return Promise.resolve(jsonResponse(FIXTURE_SUPPLIERS));
      if (url.endsWith('/api/hitl/queue')) return Promise.resolve(jsonResponse([]));
      if (url.endsWith('/api/agent/what-if') && init?.method === 'POST') {
        const body = JSON.parse(String(init.body));
        expect(body.scenario_code).toBe('DEMAND_SPIKE_DELAY');
        return Promise.resolve(
          jsonResponse(
            {
              run_id: RUN_ID,
              stream_url: `/api/agent/runs/${RUN_ID}/stream`,
              mode: 'LIVE_GEMINI',
            },
            202,
          ),
        );
      }
      if (url.endsWith(`/api/agent/runs/${RUN_ID}/stream`)) {
        return Promise.resolve(sseResponse(FIVE_STEP_EVENTS));
      }
      if (url.endsWith(`/api/hitl/queue/${DRAFT_ID}`)) {
        return Promise.resolve(jsonResponse(FIXTURE_DRAFT));
      }
      return Promise.resolve(jsonResponse({}, 404));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(
      <CommandCenterPage
        baseUrl={BASE_URL}
        demoSessionActive={true}
        demoSessionToken="token-123"
      />,
    );

    await waitFor(() => {
      expect(screen.getAllByText('Dapur Pusat Kemang').length).toBeGreaterThanOrEqual(1);
    });

    await user.click(
      screen.getByRole('button', { name: /lonjakan permintaan/i }),
    );

    await waitFor(() => {
      expect(screen.getByText(/Burn rate Kemang melonjak 2x lipat/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Draf siap ditinjau Manajer Operasional/i)).toBeInTheDocument();
    expect(screen.getByText('Fillet Salmon Segar')).toBeInTheDocument();
    expect(screen.getByText('PT Bahari Cepat')).toBeInTheDocument();
    expect(screen.getAllByText('WASTE_RISK_WARNING').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('PENDING_APPROVAL')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^approve$/i })).toBeEnabled();

    const approveCalls = fetchMock.mock.calls.filter(([url]) =>
      String(url).endsWith(`/api/hitl/queue/${DRAFT_ID}/approve`),
    );
    expect(approveCalls).toHaveLength(0);
  });

  it('requires confirmation dialog before resetting and aborts active SSE without error alarm', async () => {
    const user = userEvent.setup();
    let streamAborted = false;
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url.endsWith('/api/branches')) return Promise.resolve(jsonResponse(FIXTURE_BRANCHES));
      if (url.endsWith('/api/ingredients')) return Promise.resolve(jsonResponse(FIXTURE_INGREDIENTS));
      if (url.endsWith('/api/suppliers')) return Promise.resolve(jsonResponse(FIXTURE_SUPPLIERS));
      if (url.endsWith('/api/hitl/queue')) return Promise.resolve(jsonResponse([FIXTURE_DRAFT]));
      if (url.endsWith('/api/agent/what-if') && init?.method === 'POST') {
        return Promise.resolve(
          jsonResponse(
            {
              run_id: RUN_ID,
              stream_url: `/api/agent/runs/${RUN_ID}/stream`,
              mode: 'LIVE_GEMINI',
            },
            202,
          ),
        );
      }
      if (url.endsWith(`/api/agent/runs/${RUN_ID}/stream`)) {
        return new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () => {
            streamAborted = true;
            reject(new DOMException('Aborted', 'AbortError'));
          });
        });
      }
      if (url.endsWith('/api/demo/reset') && init?.method === 'POST') {
        return Promise.resolve(jsonResponse({ message: 'Data simulasi direset.' }));
      }
      return Promise.resolve(jsonResponse({}, 404));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(
      <CommandCenterPage
        baseUrl={BASE_URL}
        demoSessionActive={true}
        demoSessionToken="token-123"
      />,
    );

    await waitFor(() => {
      expect(screen.getAllByText('Dapur Pusat Kemang').length).toBeGreaterThanOrEqual(1);
    });

    await user.click(
      screen.getByRole('button', { name: /lonjakan permintaan/i }),
    );

    // Click Reset -> modal appears, zero reset request yet
    await user.click(screen.getByRole('button', { name: /reset data simulasi/i }));
    const dialog = screen.getByRole('dialog');
    expect(dialog).toBeInTheDocument();

    const resetCallsBeforeCancel = fetchMock.mock.calls.filter(([url]) =>
      String(url).endsWith('/api/demo/reset'),
    );
    expect(resetCallsBeforeCancel).toHaveLength(0);

    // Cancel closes dialog without resetting
    await user.click(within(dialog).getByRole('button', { name: /batal/i }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    // Open again and confirm
    await user.click(screen.getByRole('button', { name: /reset data simulasi/i }));
    const dialogAgain = screen.getByRole('dialog');
    await user.click(within(dialogAgain).getByRole('button', { name: /ya, reset data/i }));

    await waitFor(() => {
      const resetCalls = fetchMock.mock.calls.filter(([url]) =>
        String(url).endsWith('/api/demo/reset'),
      );
      expect(resetCalls).toHaveLength(1);
    });
    expect(streamAborted).toBe(true);
    expect(screen.queryByText(/aliran terputus|abort/i)).not.toBeInTheDocument();
  });

  it('prevents duplicate Approve clicks and keeps draft open on 409 Pre-Flight stale error', async () => {
    const user = userEvent.setup();
    let resolveApprove: (res: Response) => void = () => {};
    let approveCallCount = 0;

    vi.stubGlobal(
      'fetch',
      vi.fn((url: string, init?: RequestInit) => {
        if (url.endsWith('/api/branches')) return Promise.resolve(jsonResponse(FIXTURE_BRANCHES));
        if (url.endsWith('/api/ingredients')) return Promise.resolve(jsonResponse(FIXTURE_INGREDIENTS));
        if (url.endsWith('/api/suppliers')) return Promise.resolve(jsonResponse(FIXTURE_SUPPLIERS));
        if (url.endsWith('/api/hitl/queue')) return Promise.resolve(jsonResponse([FIXTURE_DRAFT]));
        if (url.endsWith(`/api/hitl/queue/${DRAFT_ID}/approve`) && init?.method === 'POST') {
          approveCallCount += 1;
          return new Promise<Response>((resolve) => {
            resolveApprove = resolve;
          });
        }
        return Promise.resolve(jsonResponse({}, 404));
      }),
    );

    render(
      <CommandCenterPage
        baseUrl={BASE_URL}
        demoSessionActive={true}
        demoSessionToken="token-123"
      />,
    );

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /^approve$/i })).toBeEnabled();
    });

    const approveButton = screen.getByRole('button', { name: /^approve$/i });
    await user.click(approveButton);
    expect(approveButton).toBeDisabled();
    await user.click(approveButton);
    expect(approveCallCount).toBe(1);

    resolveApprove(
      jsonResponse(
        {
          code: 'PREFLIGHT_STALE_DATA',
          message: 'Data batch sudah berubah sejak snapshot dibuat.',
        },
        409,
      ),
    );

    await waitFor(() => {
      expect(
        screen.getByText(/data batch sudah berubah sejak snapshot dibuat/i),
      ).toBeInTheDocument();
    });
    expect(screen.getByText('Fillet Salmon Segar')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^approve$/i })).toBeEnabled();
  });

  it('shows friendly crimson error with Coba Lagi when initial load receives HTML 502', async () => {
    const user = userEvent.setup();
    let shouldFail = true;

    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) => {
        if (shouldFail) {
          return Promise.resolve(
            new Response('<html>502 Bad Gateway</html>', {
              status: 502,
              headers: { 'Content-Type': 'text/html' },
            }),
          );
        }
        if (url.endsWith('/api/branches')) return Promise.resolve(jsonResponse(FIXTURE_BRANCHES));
        if (url.endsWith('/api/ingredients')) return Promise.resolve(jsonResponse(FIXTURE_INGREDIENTS));
        if (url.endsWith('/api/suppliers')) return Promise.resolve(jsonResponse(FIXTURE_SUPPLIERS));
        if (url.endsWith('/api/hitl/queue')) return Promise.resolve(jsonResponse([]));
        return Promise.resolve(jsonResponse({}, 404));
      }),
    );

    render(<CommandCenterPage baseUrl={BASE_URL} demoSessionActive={true} />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /coba lagi/i })).toBeInTheDocument();
    });
    expect(screen.queryByText(/Unexpected token/i)).not.toBeInTheDocument();

    shouldFail = false;
    await user.click(screen.getByRole('button', { name: /coba lagi/i }));

    await waitFor(() => {
      expect(screen.getAllByText('Dapur Pusat Kemang').length).toBeGreaterThanOrEqual(1);
    });
  });
});
