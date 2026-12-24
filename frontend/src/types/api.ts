/** Contract aligned with docs/api/openapi.json (HealthResponse). */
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
