import type { HealthCheckResult, HealthResponse } from '../types/api';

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

/** Check backend & PostgreSQL Neon health with an explicit 8-second timeout. */
export async function fetchHealth(
  baseUrl: string = getApiBaseUrl(),
): Promise<HealthCheckResult> {
  const controller = new AbortController();
  const timeoutId = globalThis.setTimeout(() => controller.abort(), HEALTH_TIMEOUT_MS);
  const checkedAt = formatCheckedAt(new Date());

  try {
    const response = await fetch(`${getApiBaseUrl(baseUrl)}/api/health`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal: controller.signal,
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
        'Tidak dapat menjangkau server backend. Pastikan FastAPI aktif dan alamat API sudah sesuai.',
      checkedAt,
    };
  } finally {
    globalThis.clearTimeout(timeoutId);
  }
}
