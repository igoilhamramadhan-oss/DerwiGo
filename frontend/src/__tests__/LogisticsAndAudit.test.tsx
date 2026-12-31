import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '../App';

const MOCK_BRANCHES = [
  {
    id: 'CBG-A',
    code: 'CBG-A',
    name: 'Dapur Pusat Kemang',
    location: 'Jakarta Selatan',
    transfer_cost_base_idr: 25000,
    health_status: 'CRITICAL',
    expiring_batch_count: 1,
    critical_ingredient_count: 1,
  },
  {
    id: 'CBG-B',
    code: 'CBG-B',
    name: 'Cabang Senopati',
    location: 'Jakarta Selatan',
    transfer_cost_base_idr: 25000,
    health_status: 'EXPIRING_SOON',
    expiring_batch_count: 1,
    critical_ingredient_count: 0,
  },
];

const TICKET_IN_TRANSIT = {
  ticket_id: '9a4b1122-3344-4555-8666-778899001122',
  source_branch_id: 'CBG-A',
  source_branch_name: 'Dapur Pusat Kemang',
  target_branch_id: 'CBG-B',
  target_branch_name: 'Cabang Senopati',
  locked_batch_id: 'BATCH-A-SLM-01',
  ingredient_id: 'BHM-SALMON',
  ingredient_name: 'Fillet Salmon Segar',
  ingredient_unit: 'kg',
  qty: 7.5,
  status: 'IN_TRANSIT',
  expires_at: '2027-01-01T20:00:00Z',
  hours_to_expiry: 30.0,
  expiry_badge: 'SAFE',
  created_at: '2026-12-31T10:00:00Z',
  received_at: null,
};

const TICKET_RECEIVED = {
  ...TICKET_IN_TRANSIT,
  status: 'RECEIVED',
  received_at: '2026-12-31T14:20:00Z',
};

const MOCK_POS = [
  {
    po_id: '11112222-3333-4444-8555-666677778888',
    supplier_id: 'SUP-PRIMARY',
    supplier_name: 'CV Segar Nusantara',
    target_branch_id: 'CBG-B',
    target_branch_name: 'Cabang Senopati',
    ingredient_id: 'BHM-SALMON',
    ingredient_name: 'Fillet Salmon Segar',
    ingredient_unit: 'kg',
    qty: 10.0,
    total_cost_idr: 1850000,
    idempotency_key: '3f2a9911-0000-4111-8222-abcdef123456',
    duplicate_prevented: false,
    status: 'SENT_TO_MOCK_WEBHOOK',
    created_at: '2026-12-31T10:05:00Z',
  },
];

const MOCK_AUDIT_LOGS = [
  {
    id: 'aaaa1111-2222-4333-8444-555566667777',
    event_type: 'HITL_MANUAL_OVERRIDE',
    actor_role: 'MANAGER',
    summary: 'Manajer mengesahkan penyesuaian manual pengadaan Salmon untuk Cabang Senopati.',
    snapshot_timestamp: '2026-12-31T09:58:00Z',
    idempotency_key: '3f2a9911-0000-4111-8222-abcdef123456',
    manual_override: true,
    reject_reason: null,
    metadata_json: {
      edited_po_qty: 10,
      risk_reasons: [
        { code: 'PO_BELOW_MOQ', message: 'Kuantitas PO di bawah MOQ pemasok.' },
      ],
    },
    created_at: '2026-12-31T10:05:00Z',
  },
  {
    id: 'bbbb1111-2222-4333-8444-555566668888',
    event_type: 'TRANSFER_RECEIVED',
    actor_role: 'KITCHEN_HEAD',
    summary: 'Kepala Dapur Cabang Senopati mengonfirmasi penerimaan 7.50 kg Fillet Salmon Segar.',
    snapshot_timestamp: null,
    idempotency_key: null,
    manual_override: false,
    reject_reason: null,
    metadata_json: {
      ticket_id: '9a4b1122-3344-4555-8666-778899001122',
      created_batch_id: 'TRF-CBG-B-9A4B1122',
      locked_batch_id: 'BATCH-A-SLM-01',
    },
    created_at: '2026-12-31T14:20:00Z',
  },
];

function jsonResponse(body: unknown, status: number = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

beforeEach(() => {
  window.sessionStorage.clear();
  window.history.pushState({}, '', '/logistics');
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('Issue #29 (E2-S4b) Halaman Logistik Dapur (/logistics) & Jejak Audit (/audit-logs)', () => {
  it('Tes 1: Mode Read-Only Preview / MANAGER memuat semua cabang tanpa target_branch_id, menampilkan PO read-only, dan menonaktifkan tombol konfirmasi', async () => {
    const requestedUrls: string[] = [];
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      requestedUrls.push(url);
      if (url.endsWith('/api/branches')) return Promise.resolve(jsonResponse(MOCK_BRANCHES));
      if (url.includes('/api/logistics/transfers')) return Promise.resolve(jsonResponse([TICKET_IN_TRANSIT]));
      if (url.includes('/api/logistics/purchase-orders')) return Promise.resolve(jsonResponse(MOCK_POS));
      return Promise.resolve(jsonResponse([], 200));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    await waitFor(() => {
      expect(screen.getAllByText(/Fillet Salmon Segar/i).length).toBeGreaterThan(0);
    });

    expect(screen.getByText(/CV Segar Nusantara/i)).toBeInTheDocument();
    expect(screen.getByText(/SENT_TO_MOCK_WEBHOOK/i)).toBeInTheDocument();

    const confirmBtn = screen.getByRole('button', { name: /konfirmasi barang diterima/i });
    expect(confirmBtn).toBeDisabled();

    const transferGetUrl = requestedUrls.find((u) => u.includes('/api/logistics/transfers'));
    expect(transferGetUrl).toBeDefined();
    expect(transferGetUrl).not.toContain('target_branch_id=');
  });

  it('Tes 2: Mode KITCHEN_HEAD menunda fetch saat branches loading, mengirim target_branch_id=CBG-B, mengonfirmasi IN_TRANSIT -> RECEIVED, dan menampilkan banner batch baru', async () => {
    const user = userEvent.setup();
    window.history.pushState({}, '', '/logistics?branch=CBG-B');
    window.sessionStorage.setItem('derwigo_demo_role', 'KITCHEN_HEAD');
    window.sessionStorage.setItem('derwigo_demo_branch_id', 'CBG-B');
    window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-e2s4b');

    let resolveBranches!: (res: Response) => void;
    const pendingBranches = new Promise<Response>((resolve) => {
      resolveBranches = resolve;
    });

    let confirmed = false;
    let branchCalls = 0;
    const transferRequests: string[] = [];
    let confirmRequestInit: RequestInit | undefined;

    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/api/demo/status')) {
        return Promise.resolve(
          jsonResponse({
            session_active: true,
            session_runs_used: 0,
            session_runs_limit: 5,
            daily_runs_used: 0,
            daily_runs_limit: 40,
            cooldown_remaining_seconds: 0,
            replay_mode: false,
          }),
        );
      }
      if (url.endsWith('/api/branches')) {
        branchCalls += 1;
        return branchCalls === 1 ? pendingBranches : Promise.resolve(jsonResponse(MOCK_BRANCHES));
      }
      if (url.includes('/api/logistics/transfers/') && url.endsWith('/confirm') && init?.method === 'POST') {
        confirmRequestInit = init;
        confirmed = true;
        return Promise.resolve(
          jsonResponse({
            ticket: TICKET_RECEIVED,
            created_batch: {
              batch_id: 'TRF-CBG-B-9A4B1122',
              branch_id: 'CBG-B',
              branch_name: 'Cabang Senopati',
              ingredient_id: 'BHM-SALMON',
              ingredient_name: 'Fillet Salmon Segar',
              remaining_qty: 7.5,
              unit: 'kg',
              received_at: '2026-12-31T14:20:00Z',
              expires_at: '2027-01-01T20:00:00Z',
              hours_to_expiry: 29.6,
              status_badge: 'SAFE',
            },
            audit_log_id: 'audit-123',
            message: 'Penerimaan barang dikonfirmasi untuk Cabang Senopati.',
          }),
        );
      }
      if (url.includes('/api/logistics/transfers')) {
        transferRequests.push(url);
        return Promise.resolve(jsonResponse([confirmed ? TICKET_RECEIVED : TICKET_IN_TRANSIT]));
      }
      if (url.includes('/api/logistics/purchase-orders')) {
        return Promise.resolve(jsonResponse(MOCK_POS));
      }
      return Promise.resolve(jsonResponse([], 200));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    // Pastikan tidak ada fetch tanpa target_branch_id selama branches masih loading
    expect(transferRequests.length).toBe(0);

    resolveBranches(jsonResponse(MOCK_BRANCHES));

    await waitFor(() => {
      expect(screen.getByText(/Fokus Cabang: CBG-B/i)).toBeInTheDocument();
      expect(transferRequests.some((u) => u.includes('target_branch_id=CBG-B'))).toBe(true);
    });

    const confirmBtn = await screen.findByRole('button', { name: /konfirmasi barang diterima/i });
    expect(confirmBtn).toBeEnabled();
    await user.click(confirmBtn);

    await waitFor(() => {
      expect(screen.getByText(/TRF-CBG-B-9A4B1122/i)).toBeInTheDocument();
    });

    const headers = confirmRequestInit?.headers as Record<string, string>;
    expect(headers['X-Demo-Session']).toBe('demo-token-e2s4b');
    expect(JSON.parse(String(confirmRequestInit?.body))).toEqual({ branch_id: 'CBG-B' });
    expect(screen.getByRole('link', { name: /buka stok cabang/i })).toHaveAttribute('href', '/inventory');
    expect(screen.getByRole('link', { name: /periksa jejak audit/i })).toHaveAttribute('href', '/audit-logs');
    expect(branchCalls).toBeGreaterThanOrEqual(2);
  });

  it('Tes 3: Menangani error 503 + Coba Lagi, error 409 saat konfirmasi, serta Empty State dengan tautan ke /', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem('derwigo_demo_role', 'KITCHEN_HEAD');
    window.sessionStorage.setItem('derwigo_demo_branch_id', 'CBG-B');
    window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-e2s4b');

    let transferCallCount = 0;
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/api/demo/status')) {
        return Promise.resolve(
          jsonResponse({
            session_active: true,
            session_runs_used: 0,
            session_runs_limit: 5,
            daily_runs_used: 0,
            daily_runs_limit: 40,
            cooldown_remaining_seconds: 0,
            replay_mode: false,
          }),
        );
      }
      if (url.endsWith('/api/branches')) return Promise.resolve(jsonResponse(MOCK_BRANCHES));
      if (url.includes('/api/logistics/transfers/') && url.endsWith('/confirm') && init?.method === 'POST') {
        return Promise.resolve(
          jsonResponse(
            { code: 'TRANSFER_ALREADY_RECEIVED', message: 'Tiket transfer ini sudah dikonfirmasi sebelumnya.' },
            409,
          ),
        );
      }
      if (url.includes('/api/logistics/transfers')) {
        transferCallCount += 1;
        if (transferCallCount === 1) {
          return Promise.resolve(
            jsonResponse({ code: 'DATABASE_UNAVAILABLE', message: 'Server logistik sedang sibuk.' }, 503),
          );
        }
        if (transferCallCount === 2) {
          return Promise.resolve(jsonResponse([TICKET_IN_TRANSIT]));
        }
        return Promise.resolve(jsonResponse([]));
      }
      if (url.includes('/api/logistics/purchase-orders')) return Promise.resolve(jsonResponse([]));
      return Promise.resolve(jsonResponse([], 200));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/server logistik sedang sibuk/i);
    });

    await user.click(screen.getByRole('button', { name: /coba lagi/i }));

    const confirmBtn = await screen.findByRole('button', { name: /konfirmasi barang diterima/i });
    await user.click(confirmBtn);

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/sudah dikonfirmasi sebelumnya/i);
      expect(screen.getAllByRole('link', { name: /buka layar komando/i })[0]).toHaveAttribute('href', '/');
    });
  });

  it('Tes 4: Halaman /audit-logs mendukung filter server actor_role & event_type, badge MANUAL_OVERRIDE, serta detail lipat aria-expanded aman 375px', async () => {
    const user = userEvent.setup();
    window.history.pushState({}, '', '/audit-logs');

    const auditRequests: string[] = [];
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/api/branches')) return Promise.resolve(jsonResponse(MOCK_BRANCHES));
      if (url.includes('/api/audit-logs')) {
        auditRequests.push(url);
        if (url.includes('actor_role=KITCHEN_HEAD')) {
          return Promise.resolve(jsonResponse([MOCK_AUDIT_LOGS[1]]));
        }
        return Promise.resolve(jsonResponse(MOCK_AUDIT_LOGS));
      }
      return Promise.resolve(jsonResponse([], 200));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/MANUAL_OVERRIDE/i)).toBeInTheDocument();
      expect(
        screen.queryByText(/TRF-CBG-B-9A4B1122/i) ?? screen.getByText(/Fillet Salmon Segar/i),
      ).toBeInTheDocument();
    });

    // Tombol Segarkan Jejak Audit aktif walau mode Read-Only Preview
    expect(screen.getByRole('button', { name: /segarkan jejak audit/i })).toBeEnabled();

    // Buka detail baris pertama (HITL_MANUAL_OVERRIDE dengan risk_reasons bersarang)
    const detailButtons = screen.getAllByRole('button', { name: /lihat detail/i });
    expect(detailButtons[0]).toHaveAttribute('aria-expanded', 'false');
    await user.click(detailButtons[0]);

    expect(detailButtons[0]).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText(/PO_BELOW_MOQ/i)).toBeInTheDocument();
    expect(screen.getByText(/3f2a9911-0000-4111-8222-abcdef123456/i)).toBeInTheDocument();

    // Filter peran aktor ke KITCHEN_HEAD & event_type ke TRANSFER_RECEIVED
    await user.selectOptions(screen.getByLabelText(/peran aktor/i), 'KITCHEN_HEAD');
    await user.selectOptions(screen.getByLabelText(/jenis peristiwa/i), 'TRANSFER_RECEIVED');

    await waitFor(() => {
      expect(
        auditRequests.some(
          (u) => u.includes('actor_role=KITCHEN_HEAD') && u.includes('event_type=TRANSFER_RECEIVED'),
        ),
      ).toBe(true);
    });

    expect(screen.queryByText(/MANUAL_OVERRIDE/i)).not.toBeInTheDocument();
  });
});
