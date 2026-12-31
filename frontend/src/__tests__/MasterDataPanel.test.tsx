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

const MOCK_SUPPLIERS = [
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
  },
];

function jsonResponse(body: unknown, status: number = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function buildFetchMock(options?: {
  deleteResponse?: () => Response;
}) {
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
          session_token: 'tok-demo-35',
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
    if (url.includes('/api/branches') && method === 'GET') {
      return Promise.resolve(jsonResponse(MOCK_BRANCHES));
    }
    if (url.includes('/api/branches') && method === 'POST') {
      return Promise.resolve(
        jsonResponse(
          {
            id: 'CBG-D',
            code: 'CBG-D',
            name: 'Cabang Bintaro',
            location: 'Tangerang Selatan',
            transfer_cost_base_idr: 30000,
            health_status: 'SAFE',
            expiring_batch_count: 0,
            critical_ingredient_count: 0,
          },
          201,
        ),
      );
    }
    if (url.includes('/api/branches/') && method === 'DELETE') {
      if (options?.deleteResponse) {
        return Promise.resolve(options.deleteResponse());
      }
      return Promise.resolve(jsonResponse({ message: 'Cabang berhasil dihapus.' }));
    }
    if (url.includes('/api/ingredients') && method === 'GET') {
      return Promise.resolve(jsonResponse(MOCK_INGREDIENTS));
    }
    if (url.includes('/api/suppliers') && method === 'GET') {
      return Promise.resolve(jsonResponse(MOCK_SUPPLIERS));
    }
    if (
      url.includes('/api/batches') ||
      url.includes('/api/sales-logs') ||
      url.includes('/api/mock-suppliers/catalog') ||
      url.includes('/api/hitl/queue')
    ) {
      return Promise.resolve(jsonResponse([]));
    }
    return Promise.resolve(jsonResponse([]));
  });
}

describe('MasterDataPanel (Issue #35 — E2-S5b)', () => {
  beforeEach(() => {
    window.history.pushState({}, '', '/inventory');
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('merender tab ke-4 Master Data dengan 3 sub-tab dan tombol aksi disabled saat read-only', async () => {
    const user = userEvent.setup();
    vi.stubGlobal('fetch', buildFetchMock());
    render(<App />);

    await user.click(await screen.findByRole('tab', { name: 'Master Data' }));
    expect(await screen.findByRole('button', { name: 'Cabang' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Bahan Baku' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pemasok' })).toBeInTheDocument();

    expect(screen.getByRole('button', { name: /Tambah Cabang/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Edit' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Hapus' })).toBeDisabled();
  });

  it('menambah cabang baru (201 Created) saat sesi demo aktif', async () => {
    const user = userEvent.setup();
    vi.stubGlobal('fetch', buildFetchMock());
    render(<App />);

    await user.click((await screen.findAllByRole('button', { name: /Aktifkan Sesi Demo/i }))[0]);
    await user.click(await screen.findByRole('button', { name: 'Tambah Data Master' }));
    await user.click(await screen.findByRole('button', { name: /Tambah Cabang/i }));

    await user.type(screen.getByLabelText(/Kode Cabang/i), 'CBG-D');
    await user.type(screen.getByLabelText(/Nama Cabang/i), 'Cabang Bintaro');
    await user.type(screen.getByLabelText(/Lokasi/i), 'Tangerang Selatan');
    await user.click(screen.getByRole('button', { name: /Simpan Cabang/i }));

    expect(await screen.findByText(/Cabang berhasil ditambahkan/i)).toBeInTheDocument();
  });

  it('menampilkan dialog peringatan konflik 409 (RULE-11) saat hapus ditolak server', async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      'fetch',
      buildFetchMock({
        deleteResponse: () =>
          jsonResponse(
            {
              code: 'INTEGRITY_CONFLICT',
              message: 'Cabang tidak dapat dihapus karena masih memiliki batch aktif.',
            },
            409,
          ),
      }),
    );
    render(<App />);

    await user.click((await screen.findAllByRole('button', { name: /Aktifkan Sesi Demo/i }))[0]);
    await user.click(await screen.findByRole('tab', { name: 'Master Data' }));
    await user.click(await screen.findByRole('button', { name: 'Hapus' }));

    expect(await screen.findByRole('dialog')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Ya, Hapus' }));

    const alertDialog = await screen.findByRole('alertdialog');
    expect(alertDialog).toHaveTextContent(/masih memiliki batch aktif/i);
    await user.click(screen.getByRole('button', { name: 'Tutup' }));
    await waitFor(() => expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument());
  });
});
