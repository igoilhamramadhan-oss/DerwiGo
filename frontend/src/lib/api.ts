import type {
  BranchSummary,
  DemoActivateResponse,
  DemoStatusResponse,
  ErrorResponsePayload,
  HealthCheckResult,
  HealthResponse,
} from '../types/api';

export const DEFAULT_API_BASE_URL = 'http://localhost:8000';
export const HEALTH_TIMEOUT_MS = 8_000;

/** Normalize VITE_API_BASE_URL by removing trailing slashes and falling back locally. */
export function getApiBaseUrl(rawUrl: string = import.meta.env.VITE_API_BASE_URL ?? ''): string {
  const trimmed = rawUrl.trim().replace(/\/+$/, '');
  return trimmed || DEFAULT_API_BASE_URL;
}

function formatCheckedAt(date: Date): string {
  return date.toLocaleTimeString('id-ID', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

async function requestWithTimeout(
  url: string,
  init: RequestInit,
  timeoutMs: number = HEALTH_TIMEOUT_MS,
): Promise<Response> {
  const controller = new AbortController();
  const timeoutId = globalThis.setTimeout(() => controller.abort(), timeoutMs);

  try {
    return await fetch(url, {
      ...init,
      signal: controller.signal,
    });
  } finally {
    globalThis.clearTimeout(timeoutId);
  }
}

/** Check backend & PostgreSQL Neon health with an explicit 8-second timeout. */
export async function fetchHealth(
  baseUrl: string = getApiBaseUrl(),
): Promise<HealthCheckResult> {
  const checkedAt = formatCheckedAt(new Date());

  try {
    const response = await requestWithTimeout(`${getApiBaseUrl(baseUrl)}/api/health`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
    });

    const payload = (await response.json()) as HealthResponse;

    if (response.ok && payload.status === 'ok' && payload.database === 'connected') {
      return {
        kind: 'connected',
        message: 'Backend FastAPI & PostgreSQL Neon terhubung.',
        data: payload,
        checkedAt,
      };
    }

    return {
      kind: 'degraded',
      message: 'Backend merespons, namun database belum terhubung.',
      data: payload,
      checkedAt,
    };
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      return {
        kind: 'timeout',
        message:
          'Server belum merespons dalam 8 detik. Jika backend sedang bangun (cold-start), coba hubungkan ulang.',
        checkedAt,
      };
    }

    return {
      kind: 'offline',
      message:
        'Tidak dapat menghubungi server backend. Pastikan FastAPI aktif dan VITE_API_BASE_URL sudah benar.',
      checkedAt,
    };
  }
}

export async function fetchBranches(
  baseUrl: string = getApiBaseUrl(),
): Promise<{ ok: true; data: BranchSummary[] } | { ok: false; message: string }> {
  try {
    const response = await requestWithTimeout(`${getApiBaseUrl(baseUrl)}/api/branches`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
    });

    const payload = (await response.json()) as BranchSummary[] | ErrorResponsePayload;

    if (!response.ok) {
      const errMessage =
        typeof payload === 'object' && payload !== null && 'message' in payload
          ? payload.message
          : 'Daftar cabang gagal dimuat dari server.';
      return { ok: false, message: `Daftar cabang gagal dimuat: ${errMessage}` };
    }

    if (!Array.isArray(payload)) {
      return { ok: false, message: 'Format daftar cabang dari server tidak valid.' };
    }

    return { ok: true, data: payload };
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      return {
        ok: false,
        message: 'Daftar cabang gagal dimuat karena server belum merespons dalam 8 detik.',
      };
    }
    return {
      ok: false,
      message: 'Daftar cabang gagal dimuat dari server. Periksa koneksi backend lalu tekan Coba Lagi.',
    };
  }
}

export async function activateDemoSession(
  baseUrl: string = getApiBaseUrl(),
): Promise<{ ok: true; data: DemoActivateResponse } | { ok: false; message: string }> {
  try {
    const response = await requestWithTimeout(`${getApiBaseUrl(baseUrl)}/api/demo/activate`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });

    if (!response.ok) {
      return { ok: false, message: 'Gagal mengaktifkan sesi demo. Silakan coba lagi.' };
    }

    const payload = (await response.json()) as DemoActivateResponse;
    return { ok: true, data: payload };
  } catch {
    return {
      ok: false,
      message: 'Koneksi ke server terputus saat mengaktifkan sesi demo. Silakan coba lagi.',
    };
  }
}

export async function fetchDemoStatus(
  sessionToken: string | null,
  baseUrl: string = getApiBaseUrl(),
): Promise<DemoStatusResponse | null> {
  try {
    const headers: Record<string, string> = { Accept: 'application/json' };
    if (sessionToken) {
      headers['X-Demo-Session'] = sessionToken;
    }

    const response = await requestWithTimeout(`${getApiBaseUrl(baseUrl)}/api/demo/status`, {
      method: 'GET',
      headers,
    });

    if (!response.ok) {
      return null;
    }

    return (await response.json()) as DemoStatusResponse;
  } catch {
    return null;
  }
}
