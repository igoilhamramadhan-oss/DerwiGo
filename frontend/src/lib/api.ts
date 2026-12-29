import type {
  AgentRunStartResponse,
  BranchSummary,
  HealthCheckResult,
  HealthResponse,
  HitlActionResponse,
  HitlDraft,
  Ingredient,
  MessageResponse,
  Supplier,
  WhatIfRequest,
} from '../types/api';
import {
  approveMockDraft,
  getMockBranches,
  getMockHitlDraft,
  getMockHitlQueue,
  getMockIngredients,
  getMockSuppliers,
  resetMockState,
  startMockWhatIf,
} from './commandMock';

export const DEFAULT_API_BASE_URL = 'http://localhost:8000';
export const HEALTH_TIMEOUT_MS = 8_000;

/** Structured HTTP/API error safe for non-JSON responses such as 502 HTML proxies. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly detail?: Record<string, unknown> | null;

  constructor(
    status: number,
    code: string,
    message: string,
    detail?: Record<string, unknown> | null,
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
}

function defaultMessageForStatus(status: number): string {
  if (status === 401) {
    return 'Sesi Demo belum aktif atau sudah berakhir. Aktifkan Sesi Demo (1-Klik) untuk melanjutkan.';
  }
  if (status === 404) {
    return 'Data yang diminta tidak ditemukan di server.';
  }
  if (status === 409) {
    return 'Data sudah berubah sejak snapshot dibuat. Muat ulang atau jalankan simulasi ulang.';
  }
  if (status === 429) {
    return 'Batas kuota atau cooldown sedang aktif. Tunggu sebentar sebelum mencoba lagi.';
  }
  if (status >= 500) {
    return 'Server sedang sibuk atau belum siap merespons. Silakan coba lagi sebentar.';
  }
  return 'Permintaan gagal diproses oleh server.';
}

/** Read error responses defensively via text() so HTML 502 bodies never throw SyntaxError. */
export async function parseErrorResponse(response: Response): Promise<ApiError> {
  let code = `HTTP_${response.status}`;
  let message = defaultMessageForStatus(response.status);
  let detail: Record<string, unknown> | null | undefined;

  const rawText = await response.text().catch(() => '');
  if (rawText.trim()) {
    try {
      const parsed = JSON.parse(rawText) as {
        code?: unknown;
        message?: unknown;
        detail?: unknown;
      };
      if (typeof parsed.code === 'string' && parsed.code.trim()) {
        code = parsed.code;
      }
      if (typeof parsed.message === 'string' && parsed.message.trim()) {
        message = parsed.message;
      } else if (typeof parsed.detail === 'string' && parsed.detail.trim()) {
        message = parsed.detail;
      } else if (parsed.detail && typeof parsed.detail === 'object') {
        const nested = parsed.detail as Record<string, unknown>;
        detail = nested;
        if (typeof nested.message === 'string' && nested.message.trim()) {
          message = nested.message;
        }
        if (typeof nested.code === 'string' && nested.code.trim()) {
          code = nested.code;
        }
      }
    } catch {
      // Body is non-JSON (e.g., proxy HTML 502 page): keep friendly status message.
    }
  }

  return new ApiError(response.status, code, message, detail);
}

/** Fail-closed guard: mock adapter is only active in Vite DEV mode with explicit flag. */
export function isMockApiEnabled(
  isDev: boolean = import.meta.env.DEV,
  rawFlag: string = import.meta.env.VITE_USE_MOCK_API ?? '',
): boolean {
  return isDev === true && rawFlag === 'true';
}

/** Normalize VITE_API_BASE_URL by removing trailing slashes and falling back locally. */
export function getApiBaseUrl(rawUrl: string = import.meta.env.VITE_API_BASE_URL ?? ''): string {
  const trimmed = rawUrl.trim().replace(/\/+$/, '');
  return trimmed || DEFAULT_API_BASE_URL;
}

function buildHeaders(
  sessionToken?: string | null,
  hasJsonBody = false,
): Record<string, string> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (hasJsonBody) {
    headers['Content-Type'] = 'application/json';
  }
  if (sessionToken) {
    headers['X-Demo-Session'] = sessionToken;
  }
  return headers;
}

async function requestJson<T>(url: string, init: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  const rawText = await response.text();
  try {
    return JSON.parse(rawText) as T;
  } catch {
    throw new ApiError(
      response.status,
      'INVALID_JSON',
      'Respons server tidak dalam format JSON yang diharapkan.',
    );
  }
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

export async function fetchBranches(baseUrl: string = getApiBaseUrl()): Promise<BranchSummary[]> {
  if (isMockApiEnabled()) return getMockBranches();
  return requestJson<BranchSummary[]>(`${getApiBaseUrl(baseUrl)}/api/branches`, {
    method: 'GET',
    headers: buildHeaders(),
  });
}

export async function fetchIngredients(baseUrl: string = getApiBaseUrl()): Promise<Ingredient[]> {
  if (isMockApiEnabled()) return getMockIngredients();
  return requestJson<Ingredient[]>(`${getApiBaseUrl(baseUrl)}/api/ingredients`, {
    method: 'GET',
    headers: buildHeaders(),
  });
}

export async function fetchSuppliers(baseUrl: string = getApiBaseUrl()): Promise<Supplier[]> {
  if (isMockApiEnabled()) return getMockSuppliers();
  return requestJson<Supplier[]>(`${getApiBaseUrl(baseUrl)}/api/suppliers`, {
    method: 'GET',
    headers: buildHeaders(),
  });
}

export async function fetchHitlQueue(baseUrl: string = getApiBaseUrl()): Promise<HitlDraft[]> {
  if (isMockApiEnabled()) return getMockHitlQueue();
  return requestJson<HitlDraft[]>(`${getApiBaseUrl(baseUrl)}/api/hitl/queue`, {
    method: 'GET',
    headers: buildHeaders(),
  });
}

export async function fetchHitlDraft(
  draftId: string,
  baseUrl: string = getApiBaseUrl(),
): Promise<HitlDraft> {
  if (isMockApiEnabled()) {
    const draft = getMockHitlDraft(draftId);
    if (!draft) {
      throw new ApiError(404, 'NOT_FOUND', 'Draf keputusan HITL tidak ditemukan.');
    }
    return draft;
  }
  return requestJson<HitlDraft>(`${getApiBaseUrl(baseUrl)}/api/hitl/queue/${draftId}`, {
    method: 'GET',
    headers: buildHeaders(),
  });
}

export async function startWhatIfRun(
  payload: WhatIfRequest,
  sessionToken?: string | null,
  baseUrl: string = getApiBaseUrl(),
): Promise<AgentRunStartResponse> {
  if (isMockApiEnabled()) return startMockWhatIf(payload.scenario_code);
  return requestJson<AgentRunStartResponse>(`${getApiBaseUrl(baseUrl)}/api/agent/what-if`, {
    method: 'POST',
    headers: buildHeaders(sessionToken, true),
    body: JSON.stringify(payload),
  });
}

export async function approveHitlDraft(
  draftId: string,
  sessionToken?: string | null,
  baseUrl: string = getApiBaseUrl(),
): Promise<HitlActionResponse> {
  if (isMockApiEnabled()) {
    const result = approveMockDraft(draftId);
    if (!result) {
      throw new ApiError(404, 'NOT_FOUND', 'Draf keputusan HITL tidak ditemukan.');
    }
    return result;
  }
  return requestJson<HitlActionResponse>(
    `${getApiBaseUrl(baseUrl)}/api/hitl/queue/${draftId}/approve`,
    {
      method: 'POST',
      headers: buildHeaders(sessionToken),
    },
  );
}

export async function resetSimulation(
  sessionToken?: string | null,
  baseUrl: string = getApiBaseUrl(),
): Promise<MessageResponse> {
  if (isMockApiEnabled()) {
    resetMockState();
    return { message: 'Data simulasi lokal berhasil direset.' };
  }
  return requestJson<MessageResponse>(`${getApiBaseUrl(baseUrl)}/api/demo/reset`, {
    method: 'POST',
    headers: buildHeaders(sessionToken),
  });
}
