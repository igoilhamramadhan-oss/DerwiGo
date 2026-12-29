/** Contracts aligned with docs/api/openapi.json (v0.1.0-baseline). */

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

export type HitlStatus =
  | 'PENDING_APPROVAL'
  | 'APPROVED'
  | 'MANUAL_OVERRIDE'
  | 'REJECTED'
  | 'STALE_REPLAN_REQUIRED';

export type RiskBadge =
  | 'SAFE'
  | 'EXPIRING_SOON'
  | 'PENDING_APPROVAL'
  | 'IN_TRANSIT'
  | 'RECEIVED'
  | 'MANUAL_OVERRIDE'
  | 'WASTE_RISK_WARNING'
  | 'REPLAY_MODE';

export type AgentToolName =
  | 'audit_inventory_and_pos'
  | 'evaluate_internal_transfer'
  | 'compare_supplier_catalog'
  | 'calculate_shelf_life_procurement'
  | 'stage_operational_drafts';

export type WhatIfScenarioCode =
  | 'DEMAND_SPIKE_DELAY'
  | 'EXPIRY_SURPLUS_RESCUE'
  | 'MOQ_WASTE_TRAP'
  | 'CUSTOM';

export type AgentTraceStatus =
  | 'RUNNING'
  | 'COMPLETED'
  | 'FAILED'
  | 'INTERRUPTED_HITL'
  | 'REPLAYED';

export interface ApiErrorPayload {
  code: string;
  message: string;
  detail?: Record<string, unknown> | null;
}

export interface MessageResponse {
  message: string;
}

export interface BranchSummary {
  id: string;
  code: string;
  name: string;
  location: string;
  transfer_cost_base_idr?: number;
  health_status: StockHealthBadge;
  expiring_batch_count: number;
  critical_ingredient_count?: number;
}

export interface Ingredient {
  id: string;
  sku: string;
  name: string;
  unit: string;
  default_shelf_life_hours: number;
  safety_stock_qty: number;
  unit_cost_idr: number;
}

export interface Supplier {
  id: string;
  name: string;
  tier: 'PRIMARY' | 'BACKUP' | 'EMERGENCY';
  ingredient_id?: string | null;
  unit_price_idr: number;
  moq_qty: number;
  lead_time_hours: number;
  is_mock_api: boolean;
}

export interface WhatIfRequest {
  scenario_code: WhatIfScenarioCode;
  target_branch_id?: string | null;
  target_ingredient_id?: string | null;
  demand_multiplier?: number;
  reject_feedback?: string | null;
}

export interface AgentRunStartResponse {
  run_id: string;
  stream_url: string;
  mode: 'LIVE_GEMINI' | 'REPLAY_MODE';
  checkpoint_step?: number;
}

export interface AgentTraceEvent {
  run_id: string;
  step_index: number;
  tool_name: AgentToolName;
  status: AgentTraceStatus;
  summary: string;
  tool_output?: Record<string, unknown> | null;
  draft_id?: string | null;
  replay_mode?: boolean;
  timestamp: string;
}

export interface HitlDraft {
  draft_id: string;
  run_id: string;
  status: HitlStatus;
  snapshot_timestamp: string;
  target_branch_id: string;
  source_branch_id?: string | null;
  locked_batch_id?: string | null;
  ingredient_id: string;
  net_deficit_qty: number;
  proposed_transfer_qty?: number;
  estimated_transfer_cost_idr?: number;
  saved_waste_value_idr?: number;
  proposed_supplier_id?: string | null;
  proposed_po_qty?: number;
  estimated_po_cost_idr?: number;
  waste_risk_warning?: boolean;
  reject_count: number;
  badges: RiskBadge[];
  reasoning_summary?: string;
}

export interface HitlActionResponse {
  draft_id: string;
  status: HitlStatus;
  preflight_passed: boolean;
  snapshot_timestamp: string;
  transfer_ticket_id?: string | null;
  purchase_order_id?: string | null;
  idempotency_key?: string | null;
}
