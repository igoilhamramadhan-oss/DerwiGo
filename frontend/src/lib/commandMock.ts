import type {
  AgentRunStartResponse,
  AgentTraceEvent,
  BranchSummary,
  HitlActionResponse,
  HitlDraft,
  Ingredient,
  Supplier,
  WhatIfScenarioCode,
} from '../types/api';

const BASELINE_BRANCHES: BranchSummary[] = [
  {
    id: 'cabang-a',
    code: 'CBG-A',
    name: 'Dapur Pusat Kemang',
    location: 'Jakarta Selatan',
    transfer_cost_base_idr: 25000,
    health_status: 'CRITICAL',
    expiring_batch_count: 1,
    critical_ingredient_count: 2,
  },
  {
    id: 'cabang-b',
    code: 'CBG-B',
    name: 'Dapur Cabang Menteng',
    location: 'Jakarta Pusat',
    transfer_cost_base_idr: 20000,
    health_status: 'EXPIRING_SOON',
    expiring_batch_count: 2,
    critical_ingredient_count: 0,
  },
  {
    id: 'cabang-c',
    code: 'CBG-C',
    name: 'Dapur Cabang Bintaro',
    location: 'Tangerang Selatan',
    transfer_cost_base_idr: 30000,
    health_status: 'SAFE',
    expiring_batch_count: 0,
    critical_ingredient_count: 0,
  },
];

const BASELINE_INGREDIENTS: Ingredient[] = [
  {
    id: 'salmon-segar',
    sku: 'BHM-01',
    name: 'Fillet Salmon Segar',
    unit: 'kg',
    default_shelf_life_hours: 72,
    safety_stock_qty: 5,
    unit_cost_idr: 185000,
  },
  {
    id: 'dada-ayam',
    sku: 'BHM-02',
    name: 'Dada Ayam Fillet',
    unit: 'kg',
    default_shelf_life_hours: 60,
    safety_stock_qty: 8,
    unit_cost_idr: 54000,
  },
  {
    id: 'susu-segar',
    sku: 'BHM-03',
    name: 'Susu Segar Pasteurisasi',
    unit: 'L',
    default_shelf_life_hours: 96,
    safety_stock_qty: 10,
    unit_cost_idr: 24000,
  },
  {
    id: 'daun-basil',
    sku: 'BHM-04',
    name: 'Daun Basil Segar',
    unit: 'ikat',
    default_shelf_life_hours: 48,
    safety_stock_qty: 6,
    unit_cost_idr: 12000,
  },
  {
    id: 'jamur-shiitake',
    sku: 'BHM-05',
    name: 'Jamur Shiitake Segar',
    unit: 'kg',
    default_shelf_life_hours: 72,
    safety_stock_qty: 4,
    unit_cost_idr: 68000,
  },
  {
    id: 'krim-masak',
    sku: 'BHM-06',
    name: 'Krim Masak Segar',
    unit: 'L',
    default_shelf_life_hours: 120,
    safety_stock_qty: 6,
    unit_cost_idr: 48000,
  },
];

const BASELINE_SUPPLIERS: Supplier[] = [
  {
    id: 'sup-utama',
    name: 'CV Segar Nusantara',
    tier: 'PRIMARY',
    ingredient_id: 'salmon-segar',
    unit_price_idr: 180000,
    moq_qty: 5,
    lead_time_hours: 18,
    is_mock_api: true,
  },
  {
    id: 'sup-cadangan',
    name: 'PT Bahari Cepat',
    tier: 'BACKUP',
    ingredient_id: 'salmon-segar',
    unit_price_idr: 195000,
    moq_qty: 10,
    lead_time_hours: 4,
    is_mock_api: true,
  },
  {
    id: 'sup-darurat',
    name: 'Pasar Pangan Kilat',
    tier: 'EMERGENCY',
    ingredient_id: 'dada-ayam',
    unit_price_idr: 62000,
    moq_qty: 0,
    lead_time_hours: 2,
    is_mock_api: true,
  },
];

let mockBranches: BranchSummary[] = structuredClone(BASELINE_BRANCHES);
let mockDrafts: HitlDraft[] = [];
const mockRunScenarios = new Map<string, WhatIfScenarioCode>();

function buildMockDraft(runId: string, scenario: WhatIfScenarioCode): HitlDraft {
  const now = new Date().toISOString();
  const draftId = crypto.randomUUID();

  if (scenario === 'EXPIRY_SURPLUS_RESCUE') {
    return {
      draft_id: draftId,
      run_id: runId,
      status: 'PENDING_APPROVAL',
      snapshot_timestamp: now,
      target_branch_id: 'cabang-c',
      source_branch_id: 'cabang-b',
      locked_batch_id: 'BCH-BSL-014',
      ingredient_id: 'daun-basil',
      net_deficit_qty: 6,
      proposed_transfer_qty: 6,
      estimated_transfer_cost_idr: 20000,
      saved_waste_value_idr: 72000,
      proposed_supplier_id: null,
      proposed_po_qty: 0,
      estimated_po_cost_idr: 0,
      waste_risk_warning: false,
      reject_count: 0,
      badges: ['PENDING_APPROVAL', 'EXPIRING_SOON'],
      reasoning_summary:
        'Seluruh defisit 6 ikat Daun Basil Segar dapat ditutup lewat transfer FEFO dari Menteng sebelum kedaluwarsa, tanpa PO tambahan.',
    };
  }

  if (scenario === 'MOQ_WASTE_TRAP') {
    return {
      draft_id: draftId,
      run_id: runId,
      status: 'PENDING_APPROVAL',
      snapshot_timestamp: now,
      target_branch_id: 'cabang-a',
      source_branch_id: null,
      locked_batch_id: null,
      ingredient_id: 'salmon-segar',
      net_deficit_qty: 4,
      proposed_transfer_qty: 0,
      estimated_transfer_cost_idr: 0,
      saved_waste_value_idr: 0,
      proposed_supplier_id: 'sup-cadangan',
      proposed_po_qty: 10,
      estimated_po_cost_idr: 1950000,
      waste_risk_warning: true,
      reject_count: 0,
      badges: ['PENDING_APPROVAL', 'WASTE_RISK_WARNING'],
      reasoning_summary:
        'Kebutuhan bersih hanya 4 kg namun MOQ minimum pemasok cadangan 10 kg. Kelebihan 6 kg memicu peringatan WASTE_RISK_WARNING.',
    };
  }

  return {
    draft_id: draftId,
    run_id: runId,
    status: 'PENDING_APPROVAL',
    snapshot_timestamp: now,
    target_branch_id: 'cabang-a',
    source_branch_id: 'cabang-b',
    locked_batch_id: 'BCH-SLM-001',
    ingredient_id: 'salmon-segar',
    net_deficit_qty: 8,
    proposed_transfer_qty: 4,
    estimated_transfer_cost_idr: 25000,
    saved_waste_value_idr: 740000,
    proposed_supplier_id: 'sup-cadangan',
    proposed_po_qty: 10,
    estimated_po_cost_idr: 1950000,
    waste_risk_warning: true,
    reject_count: 0,
    badges: ['PENDING_APPROVAL', 'WASTE_RISK_WARNING'],
    reasoning_summary:
      'Lonjakan permintaan Kemang & keterlambatan pemasok utama: utamakan transfer FEFO 4 kg dari Menteng, lalu tutup sisa defisit via PT Bahari Cepat.',
  };
}

export function getMockBranches(): BranchSummary[] {
  return structuredClone(mockBranches);
}

export function getMockIngredients(): Ingredient[] {
  return structuredClone(BASELINE_INGREDIENTS);
}

export function getMockSuppliers(): Supplier[] {
  return structuredClone(BASELINE_SUPPLIERS);
}

export function getMockHitlQueue(): HitlDraft[] {
  return structuredClone(mockDrafts);
}

export function getMockHitlDraft(draftId: string): HitlDraft | undefined {
  const found = mockDrafts.find((item) => item.draft_id === draftId);
  return found ? structuredClone(found) : undefined;
}

export function startMockWhatIf(scenario: WhatIfScenarioCode): AgentRunStartResponse {
  const runId = crypto.randomUUID();
  mockRunScenarios.set(runId, scenario);
  return {
    run_id: runId,
    stream_url: `/api/agent/runs/${runId}/stream`,
    mode: 'LIVE_GEMINI',
    checkpoint_step: 0,
  };
}

export function approveMockDraft(draftId: string): HitlActionResponse | null {
  const draft = mockDrafts.find((item) => item.draft_id === draftId);
  if (!draft) return null;

  draft.status = 'APPROVED';
  draft.badges = draft.badges.filter((badge) => badge !== 'PENDING_APPROVAL');
  draft.badges.push(draft.proposed_transfer_qty ? 'IN_TRANSIT' : 'RECEIVED');
  mockBranches = mockBranches.map((branch) =>
    branch.id === draft.target_branch_id
      ? { ...branch, health_status: 'SAFE', critical_ingredient_count: 0 }
      : branch,
  );

  return {
    draft_id: draft.draft_id,
    status: 'APPROVED',
    preflight_passed: true,
    snapshot_timestamp: draft.snapshot_timestamp,
    transfer_ticket_id: draft.proposed_transfer_qty ? crypto.randomUUID() : null,
    purchase_order_id: draft.proposed_po_qty ? crypto.randomUUID() : null,
    idempotency_key: draft.proposed_po_qty ? crypto.randomUUID() : null,
  };
}

export function resetMockState(): void {
  mockBranches = structuredClone(BASELINE_BRANCHES);
  mockDrafts = [];
  mockRunScenarios.clear();
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = globalThis.setTimeout(() => {
      cleanup();
      resolve();
    }, ms);

    const onAbort = () => {
      globalThis.clearTimeout(timer);
      cleanup();
      reject(new DOMException('Aborted', 'AbortError'));
    };

    const cleanup = () => {
      signal?.removeEventListener('abort', onAbort);
    };

    if (signal?.aborted) {
      onAbort();
      return;
    }
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

export async function runMockAgentStream(
  runId: string,
  onEvent: (event: AgentTraceEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const scenario = mockRunScenarios.get(runId) ?? 'DEMAND_SPIKE_DELAY';
  const draft = buildMockDraft(runId, scenario);

  const steps: Omit<AgentTraceEvent, 'run_id' | 'timestamp'>[] = [
    {
      step_index: 1,
      tool_name: 'audit_inventory_and_pos',
      status: 'COMPLETED',
      summary: 'Audit laju konsumsi POS dan urutan batch FEFO 3 cabang selesai.',
    },
    {
      step_index: 2,
      tool_name: 'evaluate_internal_transfer',
      status: 'COMPLETED',
      summary: draft.proposed_transfer_qty
        ? `Transfer FEFO ${draft.proposed_transfer_qty} unit layak dan lebih hemat dari bahan terbuang.`
        : 'Tidak ada batch surplus aman di atas safety stock untuk transfer internal.',
    },
    {
      step_index: 3,
      tool_name: 'compare_supplier_catalog',
      status: 'COMPLETED',
      summary: draft.proposed_supplier_id
        ? 'Membandingkan harga, MOQ, dan lead time 3 pemasok simulasi.'
        : 'Seluruh kebutuhan tertutup transfer internal; PO pemasok tidak diperlukan.',
    },
    {
      step_index: 4,
      tool_name: 'calculate_shelf_life_procurement',
      status: 'COMPLETED',
      summary: draft.waste_risk_warning
        ? 'Volume MOQ melampaui kapasitas konsumsi — WASTE_RISK_WARNING aktif.'
        : 'Volume pengadaan berada dalam batas aman umur simpan.',
    },
    {
      step_index: 5,
      tool_name: 'stage_operational_drafts',
      status: 'INTERRUPTED_HITL',
      summary: 'Draf disimpan sebagai PENDING_APPROVAL. Menunggu keputusan Manajer.',
      draft_id: draft.draft_id,
    },
  ];

  for (const step of steps) {
    await sleep(300, signal);
    if (step.status === 'INTERRUPTED_HITL') {
      mockDrafts = [draft, ...mockDrafts];
    }
    onEvent({
      ...step,
      run_id: runId,
      replay_mode: false,
      timestamp: new Date().toISOString(),
    });
  }
}
