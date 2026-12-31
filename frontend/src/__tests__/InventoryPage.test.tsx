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

const MOCK_INGREDIENTS = [
  {
    id: 'BHM-01',
    sku: 'BHM-01',
    name: 'Udang Kupas Segar',
    unit: 'kg',
    default_shelf_life_hours: 48,
    safety_stock_qty: 5,
    unit_cost_idr: 185000,
    created_at: '2026-12-30T08:00:00Z',
  },
];

const MOCK_BATCHES = [
  {
    batch_id: 'BCH-2026-001',
    branch_id: 'CBG-A',
    branch_name: 'Cabang A — Kemang',
    ingredient_id: 'BHM-01',
    ingredient_name: 'Udang Kupas Segar',
    remaining_qty: 2.5,
    unit: 'kg',
    received_at: '2026-12-30T08:00:00Z',
    expires_at: '2027-01-01T08:00:00Z',
    hours_to_expiry: 15.5,
    status_badge: 'EXPIRING_SOON',
  },
  {
    batch_id: 'BCH-2026-002',
    branch_id: 'CBG-B',
    branch_name: 'Cabang B — Senopati',
    ingredient_id: 'BHM-01',
    ingredient_name: 'Udang Kupas Segar',
    remaining_qty: 12.0,
    unit: 'kg',
    received_at: '2026-12-30T10:00:00Z',
    expires_at: '2027-01-02T18:00:00Z',
    hours_to_expiry: 49.5,
    status_badge: 'SAFE',
  },
];

const MOCK_SALES_LOGS = [
  {
    id: '11111111-1111-1111-1111-111111111111',
    branch_id: 'CBG-A',
    ingredient_id: 'BHM-01',
    qty_used: 1.5,
    note: 'Shift siang',
    recorded_at: '2026-12-31T09:10:00Z',
  },
];

const MOCK_SUPPLIER_CATALOG = [
  {
    id: 'SUP-01',
    name: 'CV Segar Nusantara',
    tier: 'PRIMARY',
    ingredient_id: 'BHM-01',
    unit_price_idr: 185000,
    price_multiplier: 1.0,
    moq_qty: 10,
    lead_time_hours: 12,
    is_mock_api: true,
    created_at: '2026-12-30T08:00:00Z',
    target_ingredient_id: 'BHM-01',
    target_ingredient_name: 'Udang Kupas Segar',
    effective_unit_price_idr: 185000,
  },
];

function jsonResponse(body: unknown, status: number = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function buildFetchMock(options?: {
  sessionActive?: boolean;
  saleResponse?: () => Response;
  batchesErrorOnce?: boolean;
}) {
  let batchesFailedOnce = false;
  return vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? 'GET').toUpperCase();

    if (url.endsWith('/api/health')) {
      return Promise.resolve(jsonResponse({ status: 'ok', database: 'connected' }));
    }
    if (url.endsWith('/api/demo/status')) {
      return Promise.resolve(
        jsonResponse({
          session_active: Boolean(options?.sessionActive),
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
          session_token: 'tok-demo-31',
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
    if (url.includes('/api/ingredients')) {
      return Promise.resolve(jsonResponse(MOCK_INGREDIENTS));
    }
    if (url.includes('/api/batches')) {
      if (options?.batchesErrorOnce && !batchesFailedOnce) {
        batchesFailedOnce = true;
        return Promise.resolve(jsonResponse({ code: 'DB_ERROR', message: 'Gagal memuat batch' }, 500));
      }
      const parsed = new URL(url);
      const branchId = parsed.searchParams.get('branch_id');
      const filtered = branchId
        ? MOCK_BATCHES.filter((b) => b.branch_id === branchId)
        : MOCK_BATCHES;
      return Promise.resolve(jsonResponse(filtered));
    }
    if (url.includes('/api/sales-logs') && method === 'GET') {
      return Promise.resolve(jsonResponse(MOCK_SALES_LOGS));
    }
    if (url.includes('/api/sales-logs') && method === 'POST') {
      if (options?.saleResponse) {
        return Promise.resolve(options.saleResponse());
      }
      return Promise.resolve(
        jsonResponse(
          {
            sale: {
              id: '22222222-2222-2222-2222-222222222222',
              branch_id: 'CBG-A',
              ingredient_id: 'BHM-01',
              qty_used: 2.0,
              note: 'Lonjakan siang',
              recorded_at: '2026-12-31T09:50:00Z',
            },
            agent_run_id: null,
          },
          201,
        ),
      );
    }
    if (url.includes('/api/mock-suppliers/catalog')) {
      return Promise.resolve(jsonResponse(MOCK_SUPPLIER_CATALOG));
    }
    if (url.includes('/api/hitl/queue')) {
      return Promise.resolve(jsonResponse([]));
    }
    return Promise.resolve(jsonResponse([], 200));
  });
}

describe('InventoryPage (Issue #31 — E2-S3b)', () => {
  beforeEach(() => {
    window.history.pushState({}, '', '/inventory');
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('merender 3 tab navigasi dengan Batch FEFO aktif default', async () => {
    vi.stubGlobal('fetch', buildFetchMock());
    render(<App />);

    expect(await screen.findByRole('tab', { name: 'Batch FEFO' })).toHaveAttribute(
      'aria-selected',
      'true',
    );
    expect(screen.getByRole('tab', { name: 'POS Manual & Riwayat' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Katalog Pemasok' })).toBeInTheDocument();

    expect(await screen.findByText('BCH-2026-001')).toBeInTheDocument();
    expect(screen.getByText('BCH-2026-002')).toBeInTheDocument();
  });

  it('menonaktifkan tombol simpan POS pada mode read-only preview', async () => {
    const user = userEvent.setup();
    vi.stubGlobal('fetch', buildFetchMock({ sessionActive: false }));
    render(<App />);

    await user.click(await screen.findByRole('tab', { name: 'POS Manual & Riwayat' }));
    const submitBtn = await screen.findByRole('button', { name: 'Catat Penjualan POS' });
    expect(submitBtn).toBeDisabled();
    expect(screen.getAllByText(/Aktifkan Sesi Demo/i).length).toBeGreaterThan(0);
  });

  it('menampilkan alert sukses & tombol cepat setelah POS manual 201 Created', async () => {
    const user = userEvent.setup();
    vi.stubGlobal('fetch', buildFetchMock({ sessionActive: false }));
    render(<App />);

    await user.click((await screen.findAllByRole('button', { name: /Aktifkan Sesi Demo/i }))[0]);
    await user.click(await screen.findByRole('tab', { name: 'POS Manual & Riwayat' }));
    const qtyInput = await screen.findByLabelText(/Jumlah Terpakai/i);
    await user.clear(qtyInput);
    await user.type(qtyInput, '2');
    await user.click(screen.getByRole('button', { name: 'Catat Penjualan POS' }));

    expect(
      await screen.findByText(/Penjualan POS berhasil dicatat/i),
    ).toBeInTheDocument();
    const jumpBtn = screen.getByRole('button', { name: 'Lihat di Tab Batch FEFO' });
    await user.click(jumpBtn);

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: 'Batch FEFO' })).toHaveAttribute(
        'aria-selected',
        'true',
      );
    });
  });

  it('menampilkan error 409 Conflict tanpa mengosongkan input pengguna', async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      'fetch',
      buildFetchMock({
        sessionActive: false,
        saleResponse: () =>
          jsonResponse(
            {
              code: 'INSUFFICIENT_STOCK',
              message: 'Stok cabang tidak mencukupi untuk jumlah yang diminta.',
            },
            409,
          ),
      }),
    );
    render(<App />);

    await user.click((await screen.findAllByRole('button', { name: /Aktifkan Sesi Demo/i }))[0]);
    await user.click(await screen.findByRole('tab', { name: 'POS Manual & Riwayat' }));
    const qtyInput = await screen.findByLabelText(/Jumlah Terpakai/i);
    await user.clear(qtyInput);
    await user.type(qtyInput, '999');
    await user.click(screen.getByRole('button', { name: 'Catat Penjualan POS' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      /Stok cabang tidak mencukupi/i,
    );
    expect(qtyInput).toHaveValue(999);
  });

  it('menampilkan katalog pemasok saat tab Katalog Pemasok diklik', async () => {
    const user = userEvent.setup();
    vi.stubGlobal('fetch', buildFetchMock());
    render(<App />);

    await user.click(await screen.findByRole('tab', { name: 'Katalog Pemasok' }));
    expect(await screen.findByText('CV Segar Nusantara')).toBeInTheDocument();
    expect(screen.getByText(/Rp 185\.000/i)).toBeInTheDocument();
  });

  it('menampilkan error dan tombol Coba Lagi saat fetch batch gagal', async () => {
    const user = userEvent.setup();
    vi.stubGlobal('fetch', buildFetchMock({ batchesErrorOnce: true }));
    render(<App />);

    expect(await screen.findByRole('alert')).toHaveTextContent(/Gagal memuat batch/i);
    await user.click(screen.getByRole('button', { name: 'Coba Lagi' }));
    expect(await screen.findByText('BCH-2026-001')).toBeInTheDocument();
  });
});
