/** Contracts aligned with docs/api/openapi.json. */
export interface HealthResponse {
  status: string;
  database: string;
}

export type HealthCheckKind = 'connected' | 'degraded' | 'timeout' | 'offline';

export interface HealthCheckResult {
  kind: HealthCheckKind;
  message: string;
  data?: HealthResponse;
  checkedAt: string;
}

export type StockHealthBadge = 'SAFE' | 'EXPIRING_SOON' | 'CRITICAL';

export interface BranchSummary {
  id: string;
  code: string;
  name: string;
  location: string;
  transfer_cost_base_idr: number;
  health_status: StockHealthBadge;
  expiring_batch_count: number;
  critical_ingredient_count: number;
}

export interface DemoStatusResponse {
  session_active: boolean;
  session_runs_used: number;
  session_runs_limit: number;
  daily_runs_used: number;
  daily_runs_limit: number;
  cooldown_remaining_seconds: number;
  replay_mode: boolean;
}

export interface DemoActivateResponse {
  session_token: string;
  role_default: string;
  demo_credentials_note: string;
  status: DemoStatusResponse;
}

export type DemoRole = 'MANAGER' | 'KITCHEN_HEAD';

export interface ErrorResponsePayload {
  code: string;
  message: string;
}
