import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import App from '../App';
import { fetchHealth, getApiBaseUrl } from '../lib/api';

function mockJsonResponse(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe('API client helpers (Issue #3 / E1-S1b)', () => {
  it('removes trailing slashes from VITE_API_BASE_URL and falls back to localhost', () => {
    expect(getApiBaseUrl('http://localhost:8000///')).toBe('http://localhost:8000');
    expect(getApiBaseUrl('')).toBe('http://localhost:8000');
    expect(getApiBaseUrl('https://api.derwigo.example/')).toBe(
      'https://api.derwigo.example',
    );
  });

  it('classifies AbortError as a friendly timeout status', async () => {
    const abortError = new DOMException('Aborted', 'AbortError');
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(abortError));

    const result = await fetchHealth('http://localhost:8000');
    expect(result.kind).toBe('timeout');
    expect(result.message).toMatch(/8 detik/i);
  });
});

describe('DerwiGo App shell health states', () => {
  it('shows loading state while checking backend health and disables retry button', async () => {
    let resolveHealthFetch: (res: Response) => void = () => {};
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => {
        if (String(input).endsWith('/api/branches')) {
          return Promise.resolve(mockJsonResponse([], 200));
        }
        if (String(input).endsWith('/api/demo/status')) {
          return Promise.resolve(
            mockJsonResponse(
              {
                session_active: false,
                session_runs_used: 0,
                session_runs_limit: 5,
                daily_runs_used: 0,
                daily_runs_limit: 40,
                cooldown_remaining_seconds: 0,
                replay_mode: false,
              },
              200,
            ),
          );
        }
        if (String(input).includes('/api/hitl/queue')) {
          return Promise.resolve(mockJsonResponse([], 200));
        }
        return new Promise<Response>((resolve) => {
          resolveHealthFetch = resolve;
        });
      }),
    );

    render(<App />);

    expect(screen.getByText(/memeriksa koneksi backend/i)).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /coba hubungkan ulang/i }),
    ).toBeDisabled();

    resolveHealthFetch(mockJsonResponse({ status: 'ok', database: 'connected' }, 200));
    await waitFor(() => {
      expect(screen.getByText('CONNECTED')).toBeInTheDocument();
    });
  });

  it('renders CONNECTED badge when backend returns 200 ok', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/api/demo/status')) {
          return Promise.resolve(
            mockJsonResponse(
              {
                session_active: false,
                session_runs_used: 0,
                session_runs_limit: 5,
                daily_runs_used: 0,
                daily_runs_limit: 40,
                cooldown_remaining_seconds: 0,
                replay_mode: false,
              },
              200,
            ),
          );
        }
        if (url.endsWith('/api/branches') || url.includes('/api/hitl/queue')) {
          return Promise.resolve(mockJsonResponse([], 200));
        }
        return Promise.resolve(
          mockJsonResponse({ status: 'ok', database: 'connected' }, 200),
        );
      }),
    );

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText('CONNECTED')).toBeInTheDocument();
    });
    expect(
      screen.getByText(/Backend FastAPI & PostgreSQL Neon terhubung/i),
    ).toBeInTheDocument();
  });

  it('renders DEGRADED state safely when backend returns 503', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/api/demo/status')) {
          return Promise.resolve(
            mockJsonResponse(
              {
                session_active: false,
                session_runs_used: 0,
                session_runs_limit: 5,
                daily_runs_used: 0,
                daily_runs_limit: 40,
                cooldown_remaining_seconds: 0,
                replay_mode: false,
              },
              200,
            ),
          );
        }
        if (url.endsWith('/api/branches') || url.includes('/api/hitl/queue')) {
          return Promise.resolve(mockJsonResponse([], 200));
        }
        return Promise.resolve(
          mockJsonResponse({ status: 'degraded', database: 'unavailable' }, 503),
        );
      }),
    );

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText('DEGRADED')).toBeInTheDocument();
    });
    expect(
      screen.getByText(/database belum terhubung/i),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Traceback/i)).not.toBeInTheDocument();
  });

  it('recovers from offline error when user clicks Coba Hubungkan Ulang', async () => {
    const user = userEvent.setup();
    let healthCalls = 0;
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      if (String(input).endsWith('/api/demo/status')) {
        return Promise.resolve(
          mockJsonResponse(
            {
              session_active: false,
              session_runs_used: 0,
              session_runs_limit: 5,
              daily_runs_used: 0,
              daily_runs_limit: 40,
              cooldown_remaining_seconds: 0,
              replay_mode: false,
            },
            200,
          ),
        );
      }
      if (String(input).endsWith('/api/branches') || String(input).includes('/api/hitl/queue')) {
        return Promise.resolve(mockJsonResponse([], 200));
      }
      healthCalls += 1;
      if (healthCalls === 1) {
        return Promise.reject(new TypeError('Failed to fetch'));
      }
      return Promise.resolve(
        mockJsonResponse({ status: 'ok', database: 'connected' }, 200),
      );
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText('OFFLINE')).toBeInTheDocument();
    });

    await user.click(
      screen.getByRole('button', { name: /coba hubungkan ulang/i }),
    );

    await waitFor(() => {
      expect(screen.getByText('CONNECTED')).toBeInTheDocument();
    });
    expect(healthCalls).toBe(2);
  });
});
