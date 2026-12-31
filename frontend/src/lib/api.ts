import type {
  AgentRunStartResponse,
  AgentRunStatusResponse,
  AgentTraceEvent,
  ApiResult,
  AuditActorRole,
  AuditLogResponse,
  BranchSummary,
  DemoActivateResponse,
  DemoResetResponse,
  DemoStatusResponse,
  ErrorResponsePayload,
  HealthCheckResult,
  HealthResponse,
  HitlApproveResponse,
  HitlDraftResponse,
  HitlEditApproveRequest,
  HitlRejectRequest,
  HitlRejectResponse,
  HitlStatus,
  OverrideConfirmationDetail,
  OverrideRiskReason,
  PreflightStaleDetail,
  PurchaseOrderListItem,
  SupplierResponse,
  TransferConfirmRequest,
  TransferConfirmResponse,
  TransferTicketResponse,
  TransferTicketStatus,
  WhatIfRequest,
} from '../types/api';

export const DEFAULT_API_BASE_URL = 'http://localhost:8000';
export const HEALTH_TIMEOUT_MS = 8_000;
export const ACTION_TIMEOUT_MS = 15_000;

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

function isPlainRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export async function parseErrorResponse(
  response: Response,
  fallbackMessage: string = `Permintaan gagal dengan status HTTP ${response.status}.`,
): Promise<ApiError> {
  // Read as text first so non-JSON proxy errors (e.g. HTML 502) never throw SyntaxError.
  const rawBody = await response.text().catch(() => '');
  if (rawBody.trim().length > 0) {
    try {
      const payload = JSON.parse(rawBody) as Partial<ErrorResponsePayload>;
      if (typeof payload.message === 'string' && payload.message.trim().length > 0) {
        return new ApiError(
          response.status,
          typeof payload.code === 'string' ? payload.code : `HTTP_${response.status}`,
          payload.message,
          isPlainRecord(payload.detail) ? payload.detail : null,
        );
      }
    } catch {
      // Fall through to safe status message when body is plain text or HTML.
    }
  }

  return new ApiError(response.status, `HTTP_${response.status}`, fallbackMessage);
}

async function parseErrorResult(
  response: Response,
  fallbackMessage: string,
): Promise<{
  ok: false;
  code?: string;
  status: number;
  message: string;
  detail?: Record<string, unknown> | null;
}> {
  const err = await parseErrorResponse(response, fallbackMessage);
  return {
    ok: false,
    code: err.code,
    status: err.status,
    message: err.message,
    detail: err.detail ?? null,
  };
}

export function extractPreflightStaleDetail(
  detail: Record<string, unknown> | null | undefined,
  fallbackDraftId: string,
): PreflightStaleDetail {
  const rawReasons = isPlainRecord(detail) && Array.isArray(detail.reasons) ? detail.reasons : [];
  const reasons = rawReasons.filter((item): item is string => typeof item === 'string' && item.trim().length > 0);
  const draftId =
    isPlainRecord(detail) && typeof detail.draft_id === 'string' ? detail.draft_id : fallbackDraftId;

  return {
    draft_id: draftId,
    status: 'STALE_REPLAN_REQUIRED',
    reasons,
  };
}

export function extractOverrideConfirmationDetail(
  detail: Record<string, unknown> | null | undefined,
  fallbackDraftId: string,
): OverrideConfirmationDetail {
  const rawRisks = isPlainRecord(detail) && Array.isArray(detail.risk_reasons) ? detail.risk_reasons : [];
  const riskReasons: OverrideRiskReason[] = [];
  for (const item of rawRisks) {
    if (
      isPlainRecord(item) &&
      typeof item.code === 'string' &&
      typeof item.message === 'string'
    ) {
      riskReasons.push({ code: item.code, message: item.message });
    }
  }

  const originalCost =
    isPlainRecord(detail) && typeof detail.original_total_cost_idr === 'number'
      ? detail.original_total_cost_idr
      : 0;
  const newCost =
    isPlainRecord(detail) && typeof detail.new_total_cost_idr === 'number'
      ? detail.new_total_cost_idr
      : 0;
  const maxConsumable =
    isPlainRecord(detail) && typeof detail.max_consumable_qty === 'number'
      ? detail.max_consumable_qty
      : null;
  const draftId =
    isPlainRecord(detail) && typeof detail.draft_id === 'string' ? detail.draft_id : fallbackDraftId;

  return {
    draft_id: draftId,
    risk_reasons: riskReasons,
    original_total_cost_idr: originalCost,
    new_total_cost_idr: newCost,
    max_consumable_qty: maxConsumable,
  };
}

function buildAuthHeaders(sessionToken: string | null, includeJsonBody: boolean = false): Record<string, string> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (includeJsonBody) {
    headers['Content-Type'] = 'application/json';
  }
  if (sessionToken) {
    headers['X-Demo-Session'] = sessionToken;
  }
  return headers;
}

export async function fetchHitlQueue(
  status?: HitlStatus,
  baseUrl: string = getApiBaseUrl(),
): Promise<ApiResult<HitlDraftResponse[]>> {
  const query = status ? `?status=${encodeURIComponent(status)}` : '';
  try {
    const response = await requestWithTimeout(
      `${getApiBaseUrl(baseUrl)}/api/hitl/queue${query}`,
      {
        method: 'GET',
        headers: { Accept: 'application/json' },
      },
      HEALTH_TIMEOUT_MS,
    );

    if (!response.ok) {
      return parseErrorResult(response, 'Antrean keputusan HITL gagal dimuat dari server.');
    }

    const payload = (await response.json()) as unknown;
    if (!Array.isArray(payload)) {
      return { ok: false, message: 'Format antrean HITL dari server tidak valid.' };
    }

    return { ok: true, data: payload as HitlDraftResponse[] };
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      return {
        ok: false,
        message: 'Antrean HITL belum merespons dalam 8 detik. Coba muat ulang.',
      };
    }
    return {
      ok: false,
      message: 'Tidak dapat memuat antrean HITL. Periksa koneksi backend lalu coba lagi.',
    };
  }
}

export async function triggerWhatIf(
  request: WhatIfRequest,
  sessionToken: string | null,
  baseUrl: string = getApiBaseUrl(),
): Promise<ApiResult<AgentRunStartResponse>> {
  try {
    const response = await requestWithTimeout(
      `${getApiBaseUrl(baseUrl)}/api/agent/what-if`,
      {
        method: 'POST',
        headers: buildAuthHeaders(sessionToken, true),
        body: JSON.stringify(request),
      },
      ACTION_TIMEOUT_MS,
    );

    if (!response.ok) {
      return parseErrorResult(response, 'Gagal menjalankan simulasi What-If. Silakan coba lagi.');
    }

    const payload = (await response.json()) as AgentRunStartResponse;
    return { ok: true, data: payload };
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      return {
        ok: false,
        message: 'Pemicu simulasi melewati batas waktu 15 detik. Silakan coba ulang.',
      };
    }
    return {
      ok: false,
      message: 'Koneksi ke server terputus saat memulai simulasi What-If.',
    };
  }
}

export async function approveHitlDraft(
  draftId: string,
  sessionToken: string | null,
  baseUrl: string = getApiBaseUrl(),
): Promise<ApiResult<HitlApproveResponse>> {
  try {
    const response = await requestWithTimeout(
      `${getApiBaseUrl(baseUrl)}/api/hitl/${encodeURIComponent(draftId)}/approve`,
      {
        method: 'POST',
        headers: buildAuthHeaders(sessionToken, false),
      },
      ACTION_TIMEOUT_MS,
    );

    if (!response.ok) {
      return parseErrorResult(response, 'Gagal mengesahkan draf HITL. Silakan coba lagi.');
    }

    const payload = (await response.json()) as HitlApproveResponse;
    return { ok: true, data: payload };
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      return {
        ok: false,
        message: 'Pengesahan keputusan melewati batas waktu 15 detik. Muat ulang antrean untuk mengecek status.',
      };
    }
    return {
      ok: false,
      message: 'Koneksi ke server terputus saat mengesahkan keputusan HITL.',
    };
  }
}

export async function fetchSuppliers(
  ingredientId?: string | null,
  baseUrl: string = getApiBaseUrl(),
): Promise<ApiResult<SupplierResponse[]>> {
  const query = ingredientId ? `?ingredient_id=${encodeURIComponent(ingredientId)}` : '';
  try {
    const response = await requestWithTimeout(
      `${getApiBaseUrl(baseUrl)}/api/suppliers${query}`,
      {
        method: 'GET',
        headers: { Accept: 'application/json' },
      },
      HEALTH_TIMEOUT_MS,
    );

    if (!response.ok) {
      return parseErrorResult(response, 'Daftar pemasok gagal dimuat dari server.');
    }

    const payload = (await response.json()) as unknown;
    if (!Array.isArray(payload)) {
      return { ok: false, message: 'Format daftar pemasok dari server tidak valid.' };
    }

    return { ok: true, data: payload as SupplierResponse[] };
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      return {
        ok: false,
        message: 'Daftar pemasok belum merespons dalam 8 detik. Coba muat ulang.',
      };
    }
    return {
      ok: false,
      message: 'Tidak dapat memuat daftar pemasok. Periksa koneksi backend lalu coba lagi.',
    };
  }
}

export async function replanHitlDraft(
  draftId: string,
  sessionToken: string | null,
  baseUrl: string = getApiBaseUrl(),
): Promise<ApiResult<AgentRunStartResponse>> {
  try {
    const response = await requestWithTimeout(
      `${getApiBaseUrl(baseUrl)}/api/hitl/${encodeURIComponent(draftId)}/replan`,
      {
        method: 'POST',
        headers: buildAuthHeaders(sessionToken, false),
      },
      ACTION_TIMEOUT_MS,
    );

    if (!response.ok) {
      return parseErrorResult(response, 'Gagal memulai perhitungan ulang agen. Silakan coba lagi.');
    }

    const payload = (await response.json()) as AgentRunStartResponse;
    return { ok: true, data: payload };
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      return {
        ok: false,
        message: 'Permintaan hitung ulang melewati batas waktu 15 detik. Silakan coba lagi.',
      };
    }
    return {
      ok: false,
      message: 'Koneksi ke server terputus saat memulai perhitungan ulang agen.',
    };
  }
}

export async function editAndApproveHitlDraft(
  draftId: string,
  request: HitlEditApproveRequest,
  sessionToken: string | null,
  baseUrl: string = getApiBaseUrl(),
): Promise<ApiResult<HitlApproveResponse>> {
  try {
    const response = await requestWithTimeout(
      `${getApiBaseUrl(baseUrl)}/api/hitl/${encodeURIComponent(draftId)}/edit-approve`,
      {
        method: 'POST',
        headers: buildAuthHeaders(sessionToken, true),
        body: JSON.stringify(request),
      },
      ACTION_TIMEOUT_MS,
    );

    if (!response.ok) {
      return parseErrorResult(response, 'Gagal menyimpan perubahan draf HITL. Silakan coba lagi.');
    }

    const payload = (await response.json()) as HitlApproveResponse;
    return { ok: true, data: payload };
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      return {
        ok: false,
        message: 'Penyimpanan perubahan melewati batas waktu 15 detik. Muat ulang antrean untuk mengecek status.',
      };
    }
    return {
      ok: false,
      message: 'Koneksi ke server terputus saat menyimpan perubahan draf HITL.',
    };
  }
}

export async function rejectHitlDraft(
  draftId: string,
  request: HitlRejectRequest,
  sessionToken: string | null,
  baseUrl: string = getApiBaseUrl(),
): Promise<ApiResult<HitlRejectResponse>> {
  try {
    const response = await requestWithTimeout(
      `${getApiBaseUrl(baseUrl)}/api/hitl/${encodeURIComponent(draftId)}/reject`,
      {
        method: 'POST',
        headers: buildAuthHeaders(sessionToken, true),
        body: JSON.stringify(request),
      },
      ACTION_TIMEOUT_MS,
    );

    if (!response.ok) {
      return parseErrorResult(response, 'Gagal mengirim penolakan draf HITL. Silakan coba lagi.');
    }

    const payload = (await response.json()) as HitlRejectResponse;
    return { ok: true, data: payload };
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      return {
        ok: false,
        message: 'Pengiriman penolakan melewati batas waktu 15 detik. Silakan coba lagi.',
      };
    }
    return {
      ok: false,
      message: 'Koneksi ke server terputus saat mengirim penolakan draf HITL.',
    };
  }
}

export async function fetchAgentRunStatus(
  runId: string,
  baseUrl: string = getApiBaseUrl(),
): Promise<ApiResult<AgentRunStatusResponse>> {
  try {
    const response = await requestWithTimeout(
      `${getApiBaseUrl(baseUrl)}/api/agent/runs/${encodeURIComponent(runId)}`,
      {
        method: 'GET',
        headers: { Accept: 'application/json' },
      },
      HEALTH_TIMEOUT_MS,
    );

    if (!response.ok) {
      return parseErrorResult(response, 'Status eksekusi agen gagal dimuat dari server.');
    }

    const payload = (await response.json()) as AgentRunStatusResponse;
    return { ok: true, data: payload };
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      return {
        ok: false,
        message: 'Pemeriksaan status eksekusi agen melewati batas waktu 8 detik.',
      };
    }
    return {
      ok: false,
      message: 'Koneksi terputus saat memeriksa status eksekusi agen.',
    };
  }
}

export async function retryAgentRun(
  runId: string,
  sessionToken: string | null,
  baseUrl: string = getApiBaseUrl(),
): Promise<ApiResult<AgentRunStartResponse>> {
  try {
    const response = await requestWithTimeout(
      `${getApiBaseUrl(baseUrl)}/api/agent/runs/${encodeURIComponent(runId)}/retry`,
      {
        method: 'POST',
        headers: buildAuthHeaders(sessionToken, false),
      },
      ACTION_TIMEOUT_MS,
    );

    if (!response.ok) {
      return parseErrorResult(response, 'Gagal melanjutkan eksekusi agen dari checkpoint.');
    }

    const payload = (await response.json()) as AgentRunStartResponse;
    return { ok: true, data: payload };
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      return {
        ok: false,
        message: 'Permintaan Retry melewati batas waktu 15 detik. Silakan coba lagi.',
      };
    }
    return {
      ok: false,
      message: 'Koneksi ke server terputus saat mencoba melanjutkan eksekusi agen.',
    };
  }
}

export async function resetDemoSimulation(
  sessionToken: string | null,
  baseUrl: string = getApiBaseUrl(),
): Promise<ApiResult<DemoResetResponse>> {
  try {
    const response = await requestWithTimeout(
      `${getApiBaseUrl(baseUrl)}/api/demo/reset`,
      {
        method: 'POST',
        headers: buildAuthHeaders(sessionToken, false),
      },
      ACTION_TIMEOUT_MS,
    );

    if (!response.ok) {
      return parseErrorResult(response, 'Reset data simulasi gagal dijalankan.');
    }

    const payload = (await response.json()) as DemoResetResponse;
    return { ok: true, data: payload };
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      return {
        ok: false,
        message: 'Permintaan reset melewati batas waktu 15 detik. Silakan coba lagi.',
      };
    }
    return {
      ok: false,
      message: 'Koneksi ke server terputus saat mereset data simulasi.',
    };
  }
}

export interface AgentStreamHandlers {
  onEvent: (event: AgentTraceEvent) => void;
  onTerminal: (event: AgentTraceEvent) => void;
  onError: (message: string) => void;
}

function resolveStreamUrl(streamUrl: string, baseUrl: string): string {
  if (/^https?:\/\//i.test(streamUrl)) {
    return streamUrl;
  }
  const normalizedPath = streamUrl.startsWith('/') ? streamUrl : `/${streamUrl}`;
  return `${getApiBaseUrl(baseUrl)}${normalizedPath}`;
}

export function openAgentRunStream(
  streamUrl: string,
  handlers: AgentStreamHandlers,
  baseUrl: string = getApiBaseUrl(),
): () => void {
  if (typeof EventSource === 'undefined') {
    handlers.onError('Browser atau lingkungan ini tidak mendukung aliran SSE EventSource.');
    return () => {};
  }

  const es = new EventSource(resolveStreamUrl(streamUrl, baseUrl));
  let settled = false;

  const closeStream = () => {
    if (settled) {
      return;
    }
    settled = true;
    es.close();
  };

  es.onmessage = (messageEvent) => {
    if (settled) {
      return;
    }

    let parsed: AgentTraceEvent;
    try {
      parsed = JSON.parse(String(messageEvent.data)) as AgentTraceEvent;
    } catch {
      closeStream();
      handlers.onError('Data aliran penalaran agen tidak valid (format JSON rusak).');
      return;
    }

    handlers.onEvent(parsed);

    if (parsed.status === 'INTERRUPTED_HITL' || parsed.status === 'FAILED') {
      closeStream();
      handlers.onTerminal(parsed);
    }
  };

  es.onerror = () => {
    if (settled) {
      return;
    }
    closeStream();
    handlers.onError('Aliran SSE penalaran agen terputus sebelum selesai. Silakan jalankan ulang skenario.');
  };

  return closeStream;
}

function handleNetworkError(
  err: unknown,
  fallbackMessage: string,
): { ok: false; code: string; status: number; message: string } {
  if (err instanceof DOMException && err.name === 'AbortError') {
    return {
      ok: false,
      code: 'REQUEST_TIMEOUT',
      status: 0,
      message: 'Waktu tunggu koneksi ke server habis. Silakan coba lagi.',
    };
  }
  return {
    ok: false,
    code: 'NETWORK_ERROR',
    status: 0,
    message: err instanceof Error && err.message ? `${fallbackMessage} (${err.message})` : fallbackMessage,
  };
}

export async function fetchLogisticsTransfers(
  params?: {
    targetBranchId?: string | null;
    status?: TransferTicketStatus | null;
  },
  baseUrl: string = getApiBaseUrl(),
): Promise<ApiResult<TransferTicketResponse[]>> {
  const searchParams = new URLSearchParams();
  if (params?.targetBranchId) {
    searchParams.set('target_branch_id', params.targetBranchId);
  }
  if (params?.status) {
    searchParams.set('status', params.status);
  }
  const query = searchParams.toString();
  const suffix = query.length > 0 ? `?${query}` : '';

  try {
    const response = await requestWithTimeout(
      `${getApiBaseUrl(baseUrl)}/api/logistics/transfers${suffix}`,
      {
        method: 'GET',
        headers: { Accept: 'application/json' },
      },
      HEALTH_TIMEOUT_MS,
    );

    if (!response.ok) {
      return parseErrorResult(response, 'Daftar tiket transfer internal gagal dimuat dari server.');
    }

    const payload = (await response.json()) as unknown;
    if (!Array.isArray(payload)) {
      return {
        ok: false,
        code: 'INVALID_RESPONSE',
        status: response.status,
        message: 'Format daftar tiket transfer dari server tidak valid.',
      };
    }

    return { ok: true, data: payload as TransferTicketResponse[] };
  } catch (err) {
    return handleNetworkError(err, 'Daftar tiket transfer internal gagal dimuat.');
  }
}

export async function fetchLogisticsPurchaseOrders(
  targetBranchId?: string | null,
  baseUrl: string = getApiBaseUrl(),
): Promise<ApiResult<PurchaseOrderListItem[]>> {
  const query = targetBranchId ? `?target_branch_id=${encodeURIComponent(targetBranchId)}` : '';

  try {
    const response = await requestWithTimeout(
      `${getApiBaseUrl(baseUrl)}/api/logistics/purchase-orders${query}`,
      {
        method: 'GET',
        headers: { Accept: 'application/json' },
      },
      HEALTH_TIMEOUT_MS,
    );

    if (!response.ok) {
      return parseErrorResult(response, 'Daftar Purchase Order gagal dimuat dari server.');
    }

    const payload = (await response.json()) as unknown;
    if (!Array.isArray(payload)) {
      return {
        ok: false,
        code: 'INVALID_RESPONSE',
        status: response.status,
        message: 'Format daftar Purchase Order dari server tidak valid.',
      };
    }

    return { ok: true, data: payload as PurchaseOrderListItem[] };
  } catch (err) {
    return handleNetworkError(err, 'Daftar Purchase Order gagal dimuat.');
  }
}

export async function confirmLogisticsTransfer(
  ticketId: string,
  branchId: string | null,
  sessionToken: string | null,
  baseUrl: string = getApiBaseUrl(),
): Promise<ApiResult<TransferConfirmResponse>> {
  try {
    const bodyPayload: TransferConfirmRequest = branchId ? { branch_id: branchId } : {};
    const response = await requestWithTimeout(
      `${getApiBaseUrl(baseUrl)}/api/logistics/transfers/${encodeURIComponent(ticketId)}/confirm`,
      {
        method: 'POST',
        headers: buildAuthHeaders(sessionToken, true),
        body: JSON.stringify(bodyPayload),
      },
      HEALTH_TIMEOUT_MS,
    );

    if (!response.ok) {
      return parseErrorResult(response, 'Konfirmasi penerimaan barang transfer gagal diproses.');
    }

    const payload = (await response.json()) as TransferConfirmResponse;
    return { ok: true, data: payload };
  } catch (err) {
    return handleNetworkError(err, 'Konfirmasi penerimaan barang transfer gagal dikirim.');
  }
}

export async function fetchAuditLogs(
  params?: {
    actorRole?: AuditActorRole | null;
    eventType?: string | null;
    limit?: number;
  },
  baseUrl: string = getApiBaseUrl(),
): Promise<ApiResult<AuditLogResponse[]>> {
  const searchParams = new URLSearchParams();
  if (params?.actorRole) {
    searchParams.set('actor_role', params.actorRole);
  }
  if (params?.eventType) {
    searchParams.set('event_type', params.eventType);
  }
  if (typeof params?.limit === 'number' && params.limit > 0) {
    searchParams.set('limit', String(params.limit));
  }
  const query = searchParams.toString();
  const suffix = query.length > 0 ? `?${query}` : '';

  try {
    const response = await requestWithTimeout(
      `${getApiBaseUrl(baseUrl)}/api/audit-logs${suffix}`,
      {
        method: 'GET',
        headers: { Accept: 'application/json' },
      },
      HEALTH_TIMEOUT_MS,
    );

    if (!response.ok) {
      return parseErrorResult(response, 'Jejak audit gagal dimuat dari server.');
    }

    const payload = (await response.json()) as unknown;
    if (!Array.isArray(payload)) {
      return {
        ok: false,
        code: 'INVALID_RESPONSE',
        status: response.status,
        message: 'Format jejak audit dari server tidak valid.',
      };
    }

    return { ok: true, data: payload as AuditLogResponse[] };
  } catch (err) {
    return handleNetworkError(err, 'Jejak audit gagal dimuat.');
  }
}
