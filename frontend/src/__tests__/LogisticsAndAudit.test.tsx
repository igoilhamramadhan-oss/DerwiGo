import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '../App';

const MOCK_BRANCHES = [
  {
    id: 'CBG-A',
    code: 'CBG-A',
    name: 'Cabang A — Kemang',
    location: 'Jakarta Selatan',
    transfer_cost_base_idr: 25000,
    health_status: 'EXPIRING_SOON',
    expiring_batch_count: 1,
    critical_ingredient_count: 0,
  },
  {
    id: 'CBG-B',
    code: 'CBG-B',
    name: 'Cabang B — Senopati',
    location: 'Jakarta Selatan',
    transfer_cost_base_idr: 25000,
    health_status: 'SAFE',
    expiring_batch_count: 0,
    critical_ingredient_count: 0,
  },
];

const MOCK_TRANSFERS = [
  {
    ticket_id: 'aaaa1111-1111-1111-1111-111111111111',
    source_branch_id: 'CBG-A',
    source_branch_name: 'Cabang A — Kemang',
    target_branch_id: 'CBG-B',
    target_branch_name: 'Cabang B — Senopati',
    locked_batch_id: 'BCH-2026-001',
    ingredient_id: 'BHM-01',
    ingredient_name: 'Udang Kupas Segar',
    ingredient_unit: 'kg',
    qty: 3.0,
    status: 'IN_TRANSIT',
    expires_at: '2027-01-01T12:00:00Z',
    hours_to_expiry: 18.5,
    expiry_badge: 'EXPIRING_SOON',
    created_at: '2026-12-31T08:00:00Z',
    received_at: null,
  },
];

const MOCK_PURCHASE_ORDERS = [
  {
    po_id: 'bbbb2222-2222-2222-2222-222222222222',
    supplier_id: 'SUP-01',
    supplier_name: 'CV Segar Nusantara',
    target_branch_id: 'CBG-B',
    target_branch_name: 'Cabang B — Senopati',
    ingredient_id: 'BHM-01',
    ingredient_name: 'Udang Kupas Segar',
    ingredient_unit: 'kg',
    qty: 10.0,
    total_cost_idr: 1850000,
    idempotency_key: 'cccc3333-3333-3333-3333-333333333333',
    duplicate_prevented: false,
    status: 'SENT_MOCK_WEBHOOK',
    created_at: '2026-12-31T09:00:00Z',
  },
];

const MOCK_AUDIT_LOGS = [
  {
    id: 'dddd4444-4444-4444-4444-444444444444',
    event_type: 'HITL_APPROVED',
    actor_role: 'MANAGER',
    summary: 'Manajer menyetujui draf dengan perubahan jumlah',
    snapshot_timestamp: '2026-12-31T09:00:00Z',
    idempotency_key: 'cccc3333-3333-3333-3333-333333333333',
    manual_override: true,
    reject_reason: null,
    metadata_json: null,
    created_at: '2026-12-31T09:05:00Z',
  },
  {
    id: 'eeee5555-5555-5555-5555-555555555555',
    event_type: 'TRANSFER_RECEIVED',
    actor_role: 'KITCHEN_HEAD',
    summary: 'Kepala Dapur menerima transfer batch FEFO',
    snapshot_timestamp: null,
    idempotency_key: null,
    manual_override: false,
    reject_reason: null,
    metadata_json: null,
    created_at: '2026-12-31T09:10:00Z',
  },
];

function jsonResponse(body: unknown, status: number = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function buildFetchMock(options?: {
  confirmResponse?: () => Response;
  transfersErrorOnce?: boolean;
  auditLogsErrorOnce?: boolean;
}) {
  let transfersFailedOnce = false;
  let auditFailedOnce = false;

  return vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? 'GET').toUpperCase();

    if (url.endsWith('/api/health')) {
      return Promise.resolve(jsonResponse({ status: 'ok', database: 'connected' }));
    }
    if (url.endsWith('/api/demo/status')) {
      return Promise.resolve(
        jsonResponse({
          session_active: false,
          session_runs_used: 0,
          session_runs_limit: 5,
          daily_runs_used: 0,
          daily_runs_limit: 40,
          cooldown_remaining_seconds: 0,
          replay_mode: false,
          replay_reason: null,
        }),
      );
    }
    if (url.endsWith('/api/demo/activate')) {
      return Promise.resolve(
        jsonResponse({
          session_token: 'tok-demo-33',
          role_default: 'MANAGER',
          demo_credentials_note: 'Demo aktif',
          status: {
            session_active: true,
            session_runs_used: 0,
            session_runs_limit: 5,
            daily_runs_used: 0,
            daily_runs_limit: 40,
            cooldown_remaining_seconds: 0,
            replay_mode: false,
            replay_reason: null,
          },
        }),
      );
    }
    if (url.includes('/api/branches')) {
      return Promise.resolve(jsonResponse(MOCK_BRANCHES));
    }
    if (url.includes('/api/logistics/transfers') && method === 'POST') {
      if (options?.confirmResponse) {
        return Promise.resolve(options.confirmResponse());
      }
      return Promise.resolve(
        jsonResponse(
          {
            ticket: {
              ...MOCK_TRANSFERS[0],
              status: 'RECEIVED',
              received_at: '2026-12-31T10:00:00Z',
            },
            created_batch: {
              batch_id: 'TRF-CBG-B-AAAA1111',
              branch_id: 'CBG-B',
              branch_name: 'Cabang B — Senopati',
              ingredient_id: 'BHM-01',
              ingredient_name: 'Udang Kupas Segar',
              remaining_qty: 3.0,
              unit: 'kg',
              received_at: '2026-12-31T10:00:00Z',
              expires_at: '2027-01-01T12:00:00Z',
              hours_to_expiry: 18.5,
              status_badge: 'EXPIRING_SOON',
            },
            audit_log_id: 'ffff6666-6666-6666-6666-666666666666',
            message: 'Barang diterima dan batch FEFO baru telah dibuat.',
          },
          200,
        ),
      );
    }
    if (url.includes('/api/logistics/transfers') && method === 'GET') {
      if (options?.transfersErrorOnce && !transfersFailedOnce) {
        transfersFailedOnce = true;
        return Promise.resolve(
          jsonResponse({ code: 'DB_ERROR', message: 'Gagal memuat tiket transfer.' }, 500),
        );
      }
      return Promise.resolve(jsonResponse(MOCK_TRANSFERS));
    }
    if (url.includes('/api/logistics/purchase-orders')) {
      return Promise.resolve(jsonResponse(MOCK_PURCHASE_ORDERS));
    }
    if (url.includes('/api/audit-logs')) {
      if (options?.auditLogsErrorOnce && !auditFailedOnce) {
        auditFailedOnce = true;
        return Promise.resolve(
          jsonResponse({ code: 'DB_ERROR', message: 'Gagal memuat jejak audit.' }, 500),
        );
      }
      const parsed = new URL(url);
      const roleFilter = parsed.searchParams.get('actor_role');
      const filtered = roleFilter
        ? MOCK_AUDIT_LOGS.filter((log) => log.actor_role === roleFilter)
        : MOCK_AUDIT_LOGS;
      return Promise.resolve(jsonResponse(filtered));
    }
    if (url.includes('/api/hitl/queue')) {
      return Promise.resolve(jsonResponse([]));
    }
    return Promise.resolve(jsonResponse([]));
  });
}

describe('LogisticsPage & AuditLogsPage (Issue #33 — E2-S4b)', () => {
  beforeEach(() => {
    window.history.pushState({}, '', '/logistics');
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('merender 2 tab di /logistics dan menonaktifkan tombol konfirmasi di mode read-only', async () => {
    vi.stubGlobal('fetch', buildFetchMock());
    render(<App />);

    expect(await screen.findByRole('tab', { name: 'Tiket Transfer FEFO' })).toHaveAttribute(
      'aria-selected',
      'true',
    );
    expect(screen.getByRole('tab', { name: 'Daftar PO Pemasok' })).toBeInTheDocument();

    expect(await screen.findByText('BCH-2026-001')).toBeInTheDocument();
    const confirmBtn = screen.getByRole('button', { name: 'Konfirmasi Barang Diterima' });
    expect(confirmBtn).toBeDisabled();
  });

  it('mengizinkan Kepala Dapur mengonfirmasi barang diterima (200) dan menampilkan batch baru', async () => {
    const user = userEvent.setup();
    vi.stubGlobal('fetch', buildFetchMock());
    render(<App />);

    await user.click((await screen.findAllByRole('button', { name: /Aktifkan Sesi Demo/i }))[0]);
    const roleSelect = screen.getByLabelText('Role Switcher');
    await user.selectOptions(roleSelect, 'KITCHEN:CBG-B');

    const confirmBtn = await screen.findByRole('button', { name: 'Konfirmasi Barang Diterima' });
    await waitFor(() => expect(confirmBtn).toBeEnabled());
    await user.click(confirmBtn);

    expect(await screen.findByText(/TRF-CBG-B-AAAA1111/i)).toBeInTheDocument();
  });

  it('menampilkan alert merah saat konfirmasi transfer ditolak 409', async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      'fetch',
      buildFetchMock({
        confirmResponse: () =>
          jsonResponse(
            {
              code: 'TRANSFER_ALREADY_RECEIVED',
              message: 'Tiket transfer sudah dikonfirmasi sebelumnya.',
            },
            409,
          ),
      }),
    );
    render(<App />);

    await user.click((await screen.findAllByRole('button', { name: /Aktifkan Sesi Demo/i }))[0]);
    const roleSelect = screen.getByLabelText('Role Switcher');
    await user.selectOptions(roleSelect, 'KITCHEN:CBG-B');

    const confirmBtn = await screen.findByRole('button', { name: 'Konfirmasi Barang Diterima' });
    await waitFor(() => expect(confirmBtn).toBeEnabled());
    await user.click(confirmBtn);

    expect(await screen.findByRole('alert')).toHaveTextContent(
      /sudah dikonfirmasi sebelumnya/i,
    );
  });

  it('menampilkan daftar PO pemasok beserta idempotency key di tab Daftar PO Pemasok', async () => {
    const user = userEvent.setup();
    vi.stubGlobal('fetch', buildFetchMock());
    render(<App />);

    await user.click(await screen.findByRole('tab', { name: 'Daftar PO Pemasok' }));
    expect(await screen.findByText('CV Segar Nusantara')).toBeInTheDocument();
    expect(screen.getByText(/cccc3333/i)).toBeInTheDocument();
  });

  it('menampilkan error dan tombol Coba Lagi saat fetch transfer gagal', async () => {
    const user = userEvent.setup();
    vi.stubGlobal('fetch', buildFetchMock({ transfersErrorOnce: true }));
    render(<App />);

    expect(await screen.findByRole('alert')).toHaveTextContent(/Gagal memuat tiket transfer/i);
    await user.click(screen.getByRole('button', { name: 'Coba Lagi' }));
    expect(await screen.findByText('BCH-2026-001')).toBeInTheDocument();
  });

  it('merender /audit-logs, filter peran, badge MANUAL_OVERRIDE, & tombol Segarkan aktif saat read-only', async () => {
    const user = userEvent.setup();
    window.history.pushState({}, '', '/audit-logs');
    vi.stubGlobal('fetch', buildFetchMock());
    render(<App />);

    const refreshBtn = await screen.findByRole('button', { name: 'Segarkan Jejak Audit' });
    expect(refreshBtn).toBeEnabled();

    expect(await screen.findByText('MANUAL_OVERRIDE')).toBeInTheDocument();
    expect(screen.getByText(/Manajer menyetujui draf/i)).toBeInTheDocument();

    const roleFilter = screen.getByLabelText(/Filter Peran/i);
    await user.selectOptions(roleFilter, 'KITCHEN_HEAD');

    await waitFor(() => {
      expect(screen.getByText(/Kepala Dapur menerima transfer/i)).toBeInTheDocument();
      expect(screen.queryByText(/Manajer menyetujui draf/i)).not.toBeInTheDocument();
    });
  });
});
