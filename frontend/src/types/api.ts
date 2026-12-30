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

export type ApiResult<T> =
  | { ok: true; data: T }
  | { ok: false; code?: string; status?: number; message: string };

export type WhatIfScenarioCode =
  | 'DEMAND_SPIKE_DELAY'
  | 'EXPIRY_SURPLUS_RESCUE'
  | 'MOQ_WASTE_TRAP'
  | 'CUSTOM';

export interface WhatIfRequest {
  scenario_code: WhatIfScenarioCode;
  target_branch_id?: string | null;
  target_ingredient_id?: string | null;
  demand_multiplier?: number | null;
  reject_feedback?: string | null;
}

export type AgentRunMode = 'LIVE_GEMINI' | 'REPLAY_MODE';

export type AgentToolName =
  | 'audit_inventory_and_pos'
  | 'evaluate_internal_transfer'
  | 'compare_supplier_catalog'
  | 'calculate_shelf_life_procurement'
  | 'stage_operational_drafts';

export type AgentTraceStatus =
  | 'RUNNING'
  | 'COMPLETED'
  | 'FAILED'
  | 'INTERRUPTED_HITL'
  | 'REPLAYED';

export interface AgentRunStartResponse {
  run_id: string;
  stream_url: string;
  mode: AgentRunMode;
  checkpoint_step: number;
}

export interface AgentTraceEvent {
  run_id: string;
  step_index: number;
  tool_name: AgentToolName;
  status: AgentTraceStatus;
  summary: string;
  tool_output: Record<string, unknown> | null;
  draft_id: string | null;
  replay_mode: boolean;
  timestamp: string;
}

export type HitlStatus =
  | 'PENDING_APPROVAL'
  | 'APPROVED'
  | 'MANUAL_OVERRIDE'
  | 'REJECTED'
  | 'STALE_REPLAN_REQUIRED';

export interface HitlDraftResponse {
  draft_id: string;
  run_id: string;
  status: HitlStatus;
  snapshot_timestamp: string;
  target_branch_id: string;
  target_branch_name: string;
  source_branch_id: string | null;
  source_branch_name: string | null;
  locked_batch_id: string | null;
  ingredient_id: string;
  ingredient_name: string;
  ingredient_unit: string;
  net_deficit_qty: number;
  proposed_transfer_qty: number;
  estimated_transfer_cost_idr: number;
  saved_waste_value_idr: number;
  proposed_supplier_id: string | null;
  proposed_supplier_name: string | null;
  proposed_po_qty: number;
  estimated_po_cost_idr: number;
  waste_risk_warning: boolean;
  reject_count: number;
  badges: string[];
  reasoning_summary: string;
  created_at: string;
}

export interface HitlApproveResponse {
  draft: HitlDraftResponse;
  audit_log_id: string;
  message: string;
  transfer_ticket_id?: string | null;
  purchase_order_id?: string | null;
  idempotency_key?: string | null;
  duplicate_prevented?: boolean;
}

export interface ResetCounts {
  branches: number;
  ingredients: number;
  suppliers: number;
  batches: number;
  sales_logs: number;
  hitl_queue: number;
  transfer_tickets: number;
  purchase_orders: number;
  audit_logs: number;
}

export interface DemoResetResponse {
  message: string;
  reset_at: string;
  counts: ResetCounts;
}
