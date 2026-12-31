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
    health_status: 'SAFE',
    expiring_batch_count: 0,
    critical_ingredient_count: 0,
  },
  {
    id: 'CBG-B',
    code: 'CBG-B',
    name: 'Cabang Senopati',
    location: 'Jakarta Selatan',
    transfer_cost_base_idr: 25000,
    health_status: 'SAFE',
    expiring_batch_count: 0,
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

function jsonResponse(body: unknown, status: number = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function createApiFetchMock(options?: {
  branchesResponse?: Response | Promise<Response> | Error;
  activateResponse?: Response;
  statusActive?: boolean;
}) {
  return vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);

    if (url.endsWith('/api/health')) {
      return Promise.resolve(jsonResponse({ status: 'ok', database: 'connected' }));
    }

    if (url.endsWith('/api/branches')) {
      if (options?.branchesResponse instanceof Error) {
        return Promise.reject(options.branchesResponse);
      }
      if (options?.branchesResponse instanceof Promise) {
        return options.branchesResponse;
      }
      if (options?.branchesResponse) {
        return Promise.resolve(options.branchesResponse);
      }
      return Promise.resolve(jsonResponse(MOCK_BRANCHES));
    }

    if (url.endsWith('/api/demo/activate') && init?.method === 'POST') {
      return Promise.resolve(
        options?.activateResponse ??
          jsonResponse({
            session_token: 'demo-token-123',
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
          session_active: Boolean(options?.statusActive),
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
      return Promise.resolve(jsonResponse([]));
    }

    if (
      url.includes('/api/logistics/transfers') ||
      url.includes('/api/logistics/purchase-orders') ||
      url.includes('/api/audit-logs') ||
      url.includes('/api/batches') ||
      url.includes('/api/sales-logs') ||
      url.includes('/api/mock-suppliers/catalog') ||
      url.includes('/api/ingredients')
    ) {
      return Promise.resolve(jsonResponse([]));
    }

    return Promise.resolve(jsonResponse({}, 404));
  });
}

beforeEach(() => {
  window.sessionStorage.clear();
  window.history.pushState({}, '', '/');
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe('E1-S2 Navigation, Read-Only Preview, Demo 1-Klik, & Role Switcher', () => {
  it('opens / directly in read-only preview with 4 menu links, demo credentials, and disabled mutation CTA', async () => {
    vi.stubGlobal('fetch', createApiFetchMock());

    render(<App />);

    expect(screen.getByRole('link', { name: /komando/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /inventaris/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /logistik/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /audit/i })).toBeInTheDocument();

    expect(screen.getByText(/READ-ONLY PREVIEW/i)).toBeInTheDocument();
    expect(screen.getByText(/demo-manager@derwigo\.id/i)).toBeInTheDocument();
    expect(screen.getByText(/0\/5/)).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getAllByText(/Dapur Pusat Kemang/i).length).toBeGreaterThan(0);
    });

    const simulationBtn = screen.getByRole('button', {
      name: /jalankan simulasi lonjakan/i,
    });
    expect(simulationBtn).toBeDisabled();
  });

  it('activates demo session in 1-click, persists token to sessionStorage, and unlocks action button', async () => {
    const user = userEvent.setup();
    const fetchMock = createApiFetchMock();
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    const activateButtons = screen.getAllByRole('button', {
      name: /aktifkan sesi demo \(1-klik\)/i,
    });
    await user.click(activateButtons[0]);

    await waitFor(() => {
      expect(screen.getByText(/SESI DEMO AKTIF/i)).toBeInTheDocument();
    });

    expect(window.sessionStorage.getItem('derwigo_demo_session_token')).toBe(
      'demo-token-123',
    );
    expect(
      screen.getByRole('button', { name: /jalankan simulasi lonjakan/i }),
    ).toBeEnabled();
  });

  it('navigates across all 4 routes and redirects to /logistics?branch=CBG-B when switching to Kepala Dapur', async () => {
    const user = userEvent.setup();
    vi.stubGlobal('fetch', createApiFetchMock());

    render(<App />);

    await waitFor(() => {
      expect(screen.getAllByText(/Dapur Pusat Kemang/i).length).toBeGreaterThan(0);
    });

    await user.click(screen.getByRole('link', { name: /inventaris/i }));
    expect(window.location.pathname).toBe('/inventory');
    expect(
      screen.getByRole('heading', { name: /inventaris batch/i }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole('link', { name: /audit/i }));
    expect(window.location.pathname).toBe('/audit-logs');
    expect(
      screen.getByRole('heading', { name: /jejak audit/i }),
    ).toBeInTheDocument();

    const roleSelect = screen.getByLabelText(/role switcher/i);
    await user.selectOptions(roleSelect, 'KITCHEN:CBG-B');

    await waitFor(() => {
      expect(window.location.pathname).toBe('/logistics');
      expect(window.location.search).toBe('?branch=CBG-B');
    });

    expect(screen.getByText(/Fokus Cabang: CBG-B/i)).toBeInTheDocument();
  });

  it('falls back safely to the first valid branch when /logistics?branch=INVALID is opened', async () => {
    window.history.pushState({}, '', '/logistics?branch=TIDAK-ADA');
    vi.stubGlobal('fetch', createApiFetchMock());

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/Fokus Cabang: CBG-A/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/tidak ditemukan/i)).toBeInTheDocument();
  });

  it('renders loading, empty, and error + retry states cleanly for branch loading', async () => {
    const user = userEvent.setup();
    let resolvePending!: (res: Response) => void;
    const pendingPromise = new Promise<Response>((resolve) => {
      resolvePending = resolve;
    });

    vi.stubGlobal(
      'fetch',
      createApiFetchMock({ branchesResponse: pendingPromise }),
    );

    const { unmount } = render(<App />);
    expect(screen.getByText(/memuat daftar cabang/i)).toBeInTheDocument();

    resolvePending(jsonResponse([]));
    await waitFor(() => {
      expect(screen.getByText(/belum ada data cabang/i)).toBeInTheDocument();
    });
    unmount();

    const retryFetch = createApiFetchMock({
      branchesResponse: jsonResponse(
        { code: 'DATABASE_UNAVAILABLE', message: 'Database sementara tidak dapat dijangkau.' },
        503,
      ),
    });
    vi.stubGlobal('fetch', retryFetch);

    window.history.pushState({}, '', '/');
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/daftar cabang gagal dimuat/i)).toBeInTheDocument();
    });

    retryFetch.mockImplementation(createApiFetchMock());
    await user.click(screen.getByRole('button', { name: /coba lagi/i }));

    await waitFor(() => {
      expect(screen.getAllByText(/Dapur Pusat Kemang/i).length).toBeGreaterThan(0);
    });
  });
});
