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

export type ReplayReason =
  | 'SESSION_LIMIT_REACHED'
  | 'DAILY_LIMIT_REACHED'
  | 'API_KEY_UNAVAILABLE';

export interface DemoStatusResponse {
  session_active: boolean;
  session_runs_used: number;
  session_runs_limit: number;
  daily_runs_used: number;
  daily_runs_limit: number;
  cooldown_remaining_seconds: number;
  replay_mode: boolean;
  replay_reason?: ReplayReason | null;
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
  detail?: Record<string, unknown> | null;
}

export type ApiResult<T> =
  | { ok: true; data: T }
  | {
      ok: false;
      code?: string;
      status?: number;
      message: string;
      detail?: Record<string, unknown> | null;
    };

export type SupplierTier = 'PRIMARY' | 'BACKUP' | 'EMERGENCY';

export interface SupplierResponse {
  id: string;
  name: string;
  tier: SupplierTier;
  ingredient_id: string | null;
  unit_price_idr: number;
  price_multiplier: number;
  moq_qty: number;
  lead_time_hours: number;
  is_mock_api: boolean;
  created_at: string;
}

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

export type AgentRunStatus = 'PENDING' | 'RUNNING' | 'FAILED' | 'INTERRUPTED_HITL';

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
  replay_reason?: ReplayReason | null;
  quota_status?: DemoStatusResponse | null;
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

export interface AgentRunStatusResponse {
  run_id: string;
  scenario_code: string;
  mode: AgentRunMode;
  status: AgentRunStatus;
  checkpoint_step: number;
  draft_id: string | null;
  error_message: string | null;
  events: AgentTraceEvent[];
  created_at: string;
  updated_at: string;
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

export interface HitlEditApproveRequest {
  proposed_transfer_qty: number;
  proposed_po_qty: number;
  proposed_supplier_id?: string | null;
  confirm_override: boolean;
}

export interface HitlRejectRequest {
  reject_reason: string;
  close_permanently?: boolean;
  avoid_supplier_id?: string | null;
  avoid_source_branch_id?: string | null;
  prefer_fastest_lead_time?: boolean;
}

export interface HitlRejectResponse {
  draft: HitlDraftResponse;
  audit_log_id: string;
  reject_count: number;
  manual_adjustment_required: boolean;
  replan_run_id: string | null;
  stream_url: string | null;
  mode: AgentRunMode | null;
  replay_reason?: ReplayReason | null;
  quota_status?: DemoStatusResponse | null;
  message: string;
}

export interface OverrideRiskReason {
  code: string;
  message: string;
}

export interface OverrideConfirmationDetail {
  draft_id: string;
  risk_reasons: OverrideRiskReason[];
  original_total_cost_idr: number;
  new_total_cost_idr: number;
  max_consumable_qty: number | null;
}

export interface PreflightStaleDetail {
  draft_id: string;
  status: 'STALE_REPLAN_REQUIRED';
  reasons: string[];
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

export interface IngredientResponse {
  id: string;
  sku: string;
  name: string;
  unit: string;
  default_shelf_life_hours: number;
  safety_stock_qty: number;
  unit_cost_idr: number;
  created_at: string;
}

export interface SupplierCatalogItem extends SupplierResponse {
  target_ingredient_id: string | null;
  target_ingredient_name: string | null;
  effective_unit_price_idr: number | null;
}

export interface InventoryBatchResponse {
  batch_id: string;
  branch_id: string;
  branch_name: string;
  ingredient_id: string;
  ingredient_name: string;
  remaining_qty: number;
  unit: string;
  received_at: string;
  expires_at: string;
  hours_to_expiry: number;
  status_badge: StockHealthBadge;
}

export interface SalesLogCreate {
  branch_id: string;
  ingredient_id: string;
  qty_used: number;
  note?: string | null;
  trigger_agent?: boolean;
}

export interface SalesLogItem {
  id: string;
  branch_id: string;
  ingredient_id: string;
  qty_used: number;
  note: string | null;
  recorded_at: string;
}

export interface SalesLogResponse {
  sale: SalesLogItem;
  agent_run_id: string | null;
}

export type TransferTicketStatus = 'IN_TRANSIT' | 'RECEIVED';

export type AuditActorRole = 'AGENT' | 'MANAGER' | 'KITCHEN_HEAD';

export interface TransferTicketResponse {
  ticket_id: string;
  source_branch_id: string;
  source_branch_name: string;
  target_branch_id: string;
  target_branch_name: string;
  locked_batch_id: string;
  ingredient_id: string;
  ingredient_name: string;
  ingredient_unit: string;
  qty: number;
  status: TransferTicketStatus;
  expires_at: string | null;
  hours_to_expiry: number | null;
  expiry_badge: StockHealthBadge | null;
  created_at: string;
  received_at: string | null;
}

export interface TransferConfirmRequest {
  branch_id?: string | null;
}

export interface TransferConfirmResponse {
  ticket: TransferTicketResponse;
  created_batch: InventoryBatchResponse;
  audit_log_id: string;
  message: string;
}

export interface PurchaseOrderListItem {
  po_id: string;
  supplier_id: string;
  supplier_name: string;
  target_branch_id: string;
  target_branch_name: string;
  ingredient_id: string;
  ingredient_name: string;
  ingredient_unit: string;
  qty: number;
  total_cost_idr: number;
  idempotency_key: string;
  duplicate_prevented: boolean;
  status: string;
  created_at: string;
}

export interface AuditLogResponse {
  id: string;
  event_type: string;
  actor_role: AuditActorRole;
  summary: string;
  snapshot_timestamp: string | null;
  idempotency_key: string | null;
  manual_override: boolean;
  reject_reason: string | null;
  metadata_json: Record<string, unknown> | null;
  created_at: string;
}

export interface MessageResponse {
  message: string;
}

export interface BranchCreate {
  code: string;
  name: string;
  location: string;
  transfer_cost_base_idr: number;
}

export interface IngredientCreate {
  sku: string;
  name: string;
  unit: string;
  default_shelf_life_hours: number;
  safety_stock_qty: number;
  unit_cost_idr: number;
}

export interface SupplierCreate {
  name: string;
  tier: SupplierTier;
  ingredient_id?: string | null;
  unit_price_idr: number;
  price_multiplier: number;
  moq_qty: number;
  lead_time_hours: number;
}
