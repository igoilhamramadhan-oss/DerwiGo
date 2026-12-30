import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '../App';
import {
  MockEventSource,
  createCommandFetchMock,
  jsonResponse,
  makeFiveTraceEvents,
  makeHitlDraft,
  makeSuppliers,
} from './helpers/commandMock';

beforeEach(() => {
  window.sessionStorage.clear();
  window.history.pushState({}, '', '/');
  MockEventSource.reset();
  vi.stubGlobal('EventSource', MockEventSource as unknown as typeof EventSource);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('Issue #23 (E2-S1b) Gerbang HITL Lanjutan, Pre-Flight Stale, & Retry Checkpoint SSE', () => {
  it('Tes 1: Edit & Approve inline validates client inputs, locks transfer when no donor batch, shows real unit_price_idr, recovers failed supplier fetch, and approves safely', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-e2s1b');

    let supplierFetchAttempt = 0;
    const noDonorDraft = makeHitlDraft({
      draft_id: 'draft-nodonor',
      source_branch_id: null,
      source_branch_name: null,
      locked_batch_id: null,
      proposed_transfer_qty: 0,
      estimated_transfer_cost_idr: 0,
      saved_waste_value_idr: 0,
      proposed_supplier_id: null,
      proposed_supplier_name: null,
      proposed_po_qty: 0,
      estimated_po_cost_idr: 0,
    });

    const { fetchMock, state } = createCommandFetchMock({
      sessionActive: true,
      hitlQueue: [noDonorDraft],
      suppliersResponse: () => {
        supplierFetchAttempt += 1;
        if (supplierFetchAttempt === 1) {
          return jsonResponse({ code: 'DATABASE_UNAVAILABLE', message: 'Katalog pemasok gagal dimuat.' }, 503);
        }
        return jsonResponse(makeSuppliers());
      },
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    const editTrigger = await screen.findByRole('button', { name: /edit & approve/i });
    await waitFor(() => expect(editTrigger).toBeEnabled());
    await user.click(editTrigger);

    // Supplier fetch failed first time -> shows retry button
    const retrySupBtn = await screen.findByRole('button', { name: /muat ulang daftar pemasok/i });
    await user.click(retrySupBtn);

    await waitFor(() => {
      expect(state.calls.suppliers).toHaveLength(2);
      expect(state.calls.suppliers[1].ingredientId).toBe('BHM-SALMON');
    });

    const supplierSelect = screen.getByLabelText(/pemasok po/i) as HTMLSelectElement;
    // Must render real unit_price_idr (Rp 218.300) and explicit empty placeholder option
    expect(supplierSelect.value).toBe('');
    expect(within(supplierSelect).getByRole('option', { name: /pilih pemasok po/i })).toBeInTheDocument();
    expect(within(supplierSelect).getByText(/218\.300/)).toBeInTheDocument();

    // Transfer input must be locked at 0 when locked_batch_id is null
    const transferInput = screen.getByLabelText(/kuantitas transfer fefo/i) as HTMLInputElement;
    expect(transferInput).toBeDisabled();
    expect(transferInput.value).toBe('0');

    // Submitting 0 + 0 is blocked client-side (0 API calls)
    await user.click(screen.getByRole('button', { name: /simpan & sahkan perubahan/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/lebih dari 0/i);
    expect(state.calls.editApprove).toHaveLength(0);

    // Blank PO input must be blocked instead of silently turning into 0
    const poInput = screen.getByLabelText(/kuantitas po pemasok/i);
    await user.clear(poInput);
    await user.click(screen.getByRole('button', { name: /simpan & sahkan perubahan/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/wajib diisi/i);
    expect(state.calls.editApprove).toHaveLength(0);

    // More than 2 decimal places must be blocked client-side
    await user.type(poInput, '5.125');
    await user.click(screen.getByRole('button', { name: /simpan & sahkan perubahan/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/maksimal 2 angka di belakang koma/i);
    expect(state.calls.editApprove).toHaveLength(0);

    // Entering PO = 5 without choosing supplier is blocked client-side
    await user.clear(poInput);
    await user.type(poInput, '5');
    await user.click(screen.getByRole('button', { name: /simpan & sahkan perubahan/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/pemasok/i);
    expect(state.calls.editApprove).toHaveLength(0);

    // Choosing supplier and submitting succeeds as APPROVED and refreshes branches
    const branchCallsBefore = state.calls.branches;
    await user.selectOptions(supplierSelect, 'SUP-BACKUP');
    await user.click(screen.getByRole('button', { name: /simpan & sahkan perubahan/i }));

    await waitFor(() => {
      expect(state.calls.editApprove).toHaveLength(1);
    });
    expect(state.calls.editApprove[0]).toEqual({
      draftId: 'draft-nodonor',
      token: 'demo-token-e2s1b',
      body: {
        proposed_transfer_qty: 0,
        proposed_po_qty: 5,
        proposed_supplier_id: 'SUP-BACKUP',
        confirm_override: false,
      },
    });

    await waitFor(() => {
      expect(screen.getByText('APPROVED')).toBeInTheDocument();
      expect(state.calls.branches).toBeGreaterThan(branchCallsBefore);
    });
  });

  it('Tes 2: Invariant 2-step MANUAL_OVERRIDE opens alertdialog on 409, restores focus on Escape without mutation, and approves MANUAL_OVERRIDE on explicit confirm', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-e2s1b');

    const draft = makeHitlDraft({ draft_id: 'draft-ovr' });
    const { fetchMock, state } = createCommandFetchMock({
      sessionActive: true,
      hitlQueue: [draft],
      editApproveResponse: (draftId, body) => {
        if (!body.confirm_override) {
          return jsonResponse(
            {
              code: 'OVERRIDE_CONFIRMATION_REQUIRED',
              message: 'Angka ubahan Manajer melewati batas risiko pengadaan.',
              detail: {
                draft_id: draftId,
                risk_reasons: [
                  {
                    code: 'WASTE_SHELF_LIFE_EXCEEDED',
                    message: 'Kuantitas PO (10.00) melebihi kapasitas konsumsi aman (8.00).',
                  },
                  {
                    code: 'BUDGET_EXCEEDED',
                    message: 'Total estimasi biaya baru (Rp 2.208.000) melebihi rencana awal agen (Rp 1.116.500).',
                  },
                ],
                original_total_cost_idr: 1116500,
                new_total_cost_idr: 2208000,
                max_consumable_qty: 8,
              },
            },
            409,
          );
        }

        const overridden = makeHitlDraft({
          ...draft,
          status: 'MANUAL_OVERRIDE',
          proposed_po_qty: 10,
          estimated_po_cost_idr: 2183000,
          badges: ['MANUAL_OVERRIDE'],
        });
        state.hitlQueue = [overridden];
        return jsonResponse({
          draft: overridden,
          audit_log_id: 'aud-ovr-99',
          message: 'Draf keputusan HITL disetujui dengan MANUAL_OVERRIDE dan tercatat di Audit Log.',
          transfer_ticket_id: 'trf-ovr-99',
          purchase_order_id: 'po-ovr-99',
          idempotency_key: 'idem-ovr-99',
          duplicate_prevented: false,
        });
      },
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    const editBtn = await screen.findByRole('button', { name: /edit & approve/i });
    await waitFor(() => expect(editBtn).toBeEnabled());
    await user.click(editBtn);

    const poInput = await screen.findByLabelText(/kuantitas po pemasok/i);
    await user.clear(poInput);
    await user.type(poInput, '10');

    const submitEditBtn = screen.getByRole('button', { name: /simpan & sahkan perubahan/i });
    await user.click(submitEditBtn);

    // 409 opens red alertdialog with both risk reasons and cost comparison
    const dialog = await screen.findByRole('alertdialog');
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    expect(within(dialog).getByText(/WASTE_SHELF_LIFE_EXCEEDED/i)).toBeInTheDocument();
    expect(within(dialog).getByText(/BUDGET_EXCEEDED/i)).toBeInTheDocument();
    expect(within(dialog).getByText('Rp 1.116.500')).toBeInTheDocument();
    expect(within(dialog).getByText('Rp 2.208.000')).toBeInTheDocument();
    expect(state.calls.editApprove).toHaveLength(1);

    // Pressing Escape closes dialog without a second POST and returns focus to submit button
    await user.keyboard('{Escape}');
    await waitFor(() => {
      expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    });
    expect(state.calls.editApprove).toHaveLength(1);
    await waitFor(() => {
      expect(submitEditBtn).toHaveFocus();
    });

    // Submit again and explicitly confirm MANUAL_OVERRIDE
    await user.click(submitEditBtn);
    const reopenedDialog = await screen.findByRole('alertdialog');
    await user.click(
      within(reopenedDialog).getByRole('button', { name: /tetap sahkan \(manual override\)/i }),
    );

    await waitFor(() => {
      expect(state.calls.editApprove).toHaveLength(3);
    });
    expect(state.calls.editApprove[2].body.confirm_override).toBe(true);
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();

    const hitlRegion = screen.getByRole('region', { name: /antrean keputusan hitl/i });
    await waitFor(() => {
      expect(within(hitlRegion).getByText('MANUAL_OVERRIDE')).toBeInTheDocument();
      expect(within(hitlRegion).getByText(/aud-ovr-99/i)).toBeInTheDocument();
    });

    // Draft with MANUAL_OVERRIDE must appear in the Selesai tab
    await user.click(screen.getByRole('tab', { name: /selesai \(1\)/i }));
    expect(within(hitlRegion).getByText(/Fillet Salmon Segar/i)).toBeInTheDocument();
  });

  it('Tes 3: Reject 1st/2nd enforces 3-500 char reason, sends 3 quick correction filters, and streams SSE replan to load replacement draft', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-e2s1b');

    const initialDraft = makeHitlDraft({ draft_id: 'draft-r1', reject_count: 0 });
    const replannedDraft = makeHitlDraft({
      draft_id: 'draft-r2',
      run_id: 'run-replan-1',
      reject_count: 1,
      proposed_supplier_id: 'SUP-EMERGENCY',
      proposed_supplier_name: 'UD Express Dapur 24J',
    });

    const { fetchMock, state } = createCommandFetchMock({
      sessionActive: true,
      hitlQueue: [initialDraft],
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    const rejectBtn = await screen.findByRole('button', { name: /^reject$/i });
    await waitFor(() => expect(rejectBtn).toBeEnabled());
    await user.click(rejectBtn);

    expect(screen.getByText(/penolakan ke-1 dari 2 hitung ulang/i)).toBeInTheDocument();

    // Short reason (< 3 chars) blocked client-side
    const reasonInput = screen.getByLabelText(/alasan koreksi/i);
    await user.type(reasonInput, 'ok');
    await user.click(screen.getByRole('button', { name: /kirim penolakan & hitung ulang/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/minimal 3/i);
    expect(state.calls.reject).toHaveLength(0);

    // Valid reason + 2 quick correction checkboxes
    await user.clear(reasonInput);
    await user.type(reasonInput, 'Pemasok terlalu lama, cari pengiriman paling cepat.');
    await user.click(screen.getByLabelText(/hindari pemasok ini/i));
    await user.click(screen.getByLabelText(/utamakan pemasok dengan pengiriman tercepat/i));

    await user.click(screen.getByRole('button', { name: /kirim penolakan & hitung ulang/i }));

    await waitFor(() => {
      expect(state.calls.reject).toHaveLength(1);
      expect(MockEventSource.instances).toHaveLength(1);
    });
    expect(state.calls.reject[0].body).toEqual({
      reject_reason: 'Pemasok terlalu lama, cari pengiriman paling cepat.',
      close_permanently: false,
      avoid_supplier_id: 'SUP-BACKUP',
      avoid_source_branch_id: null,
      prefer_fastest_lead_time: true,
    });
    expect(MockEventSource.instances[0].url).toBe('http://localhost:8000/api/agent/runs/run-replan-1/stream');

    // Emit SSE replan completion and verify replacement draft appears
    state.hitlQueue = [replannedDraft, { ...initialDraft, status: 'REJECTED', reject_count: 1 }];
    act(() => {
      for (const evt of makeFiveTraceEvents('draft-r2', true, 'run-replan-1')) {
        MockEventSource.instances[0].emitEvent(evt);
      }
    });

    await waitFor(() => {
      expect(screen.getByText(/UD Express Dapur 24J/i)).toBeInTheDocument();
    });
  });

  it('Tes 4: Reject 3rd auto-opens HitlEditForm without SSE replan, and clicking Tutup Draf Permanen switches to Reject with close_permanently checked', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-e2s1b');

    const thirdRejectDraft = makeHitlDraft({ draft_id: 'draft-r3', reject_count: 2 });
    const { fetchMock, state } = createCommandFetchMock({
      sessionActive: true,
      hitlQueue: [thirdRejectDraft],
      rejectResponse: (draftId, body) => {
        if (body.close_permanently) {
          const closed = makeHitlDraft({
            ...thirdRejectDraft,
            draft_id: draftId,
            status: 'REJECTED',
            reject_count: 3,
            badges: ['REJECTED'],
          });
          state.hitlQueue = [closed];
          return jsonResponse({
            draft: closed,
            audit_log_id: 'aud-close-3',
            reject_count: 3,
            manual_adjustment_required: true,
            replan_run_id: null,
            stream_url: null,
            mode: null,
            message: 'Draf HITL ditutup secara permanen oleh Manajer Operasional.',
          });
        }
        const manualDraft = makeHitlDraft({
          ...thirdRejectDraft,
          draft_id: draftId,
          status: 'PENDING_APPROVAL',
          reject_count: 3,
        });
        state.hitlQueue = [manualDraft];
        return jsonResponse({
          draft: manualDraft,
          audit_log_id: 'aud-limit-3',
          reject_count: 3,
          manual_adjustment_required: true,
          replan_run_id: null,
          stream_url: null,
          mode: null,
          message: 'Batas 2x hitung ulang agen habis. Silakan sesuaikan angka manual.',
        });
      },
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    // Start on Menunggu tab to also verify auto-switch when permanently closed
    const menungguTab = await screen.findByRole('tab', { name: /menunggu \(1\)/i });
    await user.click(menungguTab);

    const rejectBtn = screen.getByRole('button', { name: /^reject$/i });
    await waitFor(() => expect(rejectBtn).toBeEnabled());
    await user.click(rejectBtn);

    // 3rd reject hides replan quick filters and shows close_permanently checkbox
    expect(screen.queryByLabelText(/hindari pemasok ini/i)).not.toBeInTheDocument();
    expect(screen.getByLabelText(/tutup draf ini secara permanen/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/alasan koreksi/i), 'Masih kurang tepat, saya atur manual.');
    await user.click(screen.getByRole('button', { name: /lanjut ke penyesuaian manual/i }));

    // Must NOT open any SSE stream, and must auto-open HitlEditForm with manual notice
    await waitFor(() => {
      expect(screen.getByText(/sesuaikan rencana pengadaan/i)).toBeInTheDocument();
      expect(screen.getByText(/batas 2x hitung ulang agen telah habis/i)).toBeInTheDocument();
    });
    expect(MockEventSource.instances).toHaveLength(0);

    // Clicking Tutup Draf Permanen inside HitlEditForm switches deterministically to Reject with checkbox checked
    await user.click(screen.getByRole('button', { name: /tutup draf permanen/i }));

    const permCheckbox = (await screen.findByLabelText(/tutup draf ini secara permanen/i)) as HTMLInputElement;
    expect(permCheckbox.checked).toBe(true);

    await user.type(screen.getByLabelText(/alasan koreksi/i), 'Batal pesan karena menu promo dihentikan.');
    await user.click(screen.getByRole('button', { name: /tutup draf permanen/i }));

    await waitFor(() => {
      expect(state.calls.reject).toHaveLength(2);
    });
    expect(state.calls.reject[1].body.close_permanently).toBe(true);

    // Auto-switched from Menunggu to Semua so REJECTED confirmation stays visible
    expect(screen.getByRole('tab', { name: /semua \(1\)/i })).toHaveAttribute('aria-selected', 'true');
    const hitlRegion = screen.getByRole('region', { name: /antrean keputusan hitl/i });
    expect(within(hitlRegion).getByText('REJECTED')).toBeInTheDocument();
    expect(within(hitlRegion).getByText(/draf hitl ditutup secara permanen/i)).toBeInTheDocument();
  });

  it('Tes 5: Pre-Flight Stale 409 from Menunggu tab switches to Hitung Ulang tab, renders terracotta banner with server reasons, and triggers 1-click /replan SSE', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-e2s1b');

    const draft = makeHitlDraft({ draft_id: 'draft-stale' });
    const { fetchMock, state } = createCommandFetchMock({
      sessionActive: true,
      hitlQueue: [draft],
      approveResponse: (draftId) => {
        const staleDraft = makeHitlDraft({
          ...draft,
          draft_id: draftId,
          status: 'STALE_REPLAN_REQUIRED',
          badges: ['STALE_REPLAN_REQUIRED'],
        });
        state.hitlQueue = [staleDraft];
        return jsonResponse(
          {
            code: 'PREFLIGHT_STALE_REPLAN_REQUIRED',
            message: 'Kondisi stok atau umur simpan telah berubah setelah draf dibuat.',
            detail: {
              draft_id: draftId,
              status: 'STALE_REPLAN_REQUIRED',
              reasons: [
                'Terdapat transaksi penjualan POS baru pada cabang terkait setelah snapshot dibuat.',
                'Sisa umur simpan batch donor BATCH-B-SLM-01 tinggal 10.50 jam (<= ambang kritis 12 jam).',
              ],
            },
          },
          409,
        );
      },
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    const menungguTab = await screen.findByRole('tab', { name: /menunggu \(1\)/i });
    await user.click(menungguTab);

    const approveBtn = screen.getByRole('button', { name: /sahkan keputusan \(approve\)/i });
    await waitFor(() => expect(approveBtn).toBeEnabled());
    await user.click(approveBtn);

    // Must switch to Hitung Ulang tab and display both server stale reasons + 1-click replan button
    await waitFor(() => {
      expect(screen.getByRole('tab', { name: /hitung ulang \(1\)/i })).toHaveAttribute('aria-selected', 'true');
    });
    expect(screen.getByText(/transaksi penjualan POS baru/i)).toBeInTheDocument();
    expect(screen.getByText(/10\.50 jam/i)).toBeInTheDocument();

    const replanBtn = screen.getByRole('button', { name: /hitung ulang agen sekarang/i });
    await user.click(replanBtn);

    await waitFor(() => {
      expect(state.calls.replan).toHaveLength(1);
      expect(state.calls.replan[0]).toEqual({ draftId: 'draft-stale', token: 'demo-token-e2s1b' });
      expect(MockEventSource.instances).toHaveLength(1);
    });
    expect(MockEventSource.instances[0].url).toBe('http://localhost:8000/api/agent/runs/run-replan-stale/stream');
  });

  it('Tes 6: SSE Retry preserves completed steps 1..K and resumes K+1..5, and EventSource onerror syncs real status via GET /api/agent/runs/{run_id}', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-e2s1b');

    let whatIfCount = 0;
    const recoveredDraft = makeHitlDraft({ draft_id: 'draft-recovered', run_id: 'run-102' });
    const retriedDraft = makeHitlDraft({ draft_id: 'draft-retried', run_id: 'run-101' });

    const { fetchMock, state } = createCommandFetchMock({
      sessionActive: true,
      hitlQueue: [],
      whatIfResponse: () => {
        whatIfCount += 1;
        const runId = whatIfCount === 1 ? 'run-101' : 'run-102';
        return jsonResponse({
          run_id: runId,
          stream_url: `/api/agent/runs/${runId}/stream`,
          mode: 'REPLAY_MODE',
          checkpoint_step: 0,
        });
      },
      agentRunStatusResponse: (runId) => {
        if (runId === 'run-102') {
          state.hitlQueue = [recoveredDraft];
          return jsonResponse({
            run_id: 'run-102',
            scenario_code: 'DEMAND_SPIKE_DELAY',
            mode: 'REPLAY_MODE',
            status: 'INTERRUPTED_HITL',
            checkpoint_step: 5,
            draft_id: 'draft-recovered',
            error_message: null,
            events: makeFiveTraceEvents('draft-recovered', true, 'run-102'),
            created_at: '2026-12-29T07:21:00Z',
            updated_at: '2026-12-29T07:21:07Z',
          });
        }
        return jsonResponse({ code: 'NOT_FOUND', message: 'Not found' }, 404);
      },
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    // Part A: Failure at step 3 -> Retry preserves steps 1..2 as Selesai
    const spikeBtn = await screen.findByRole('button', { name: /jalankan simulasi lonjakan/i });
    await waitFor(() => expect(spikeBtn).toBeEnabled());
    await user.click(spikeBtn);

    await waitFor(() => expect(MockEventSource.instances).toHaveLength(1));
    const events = makeFiveTraceEvents('draft-retried', false, 'run-101');
    act(() => {
      MockEventSource.instances[0].emitEvent(events[0]);
      MockEventSource.instances[0].emitEvent(events[1]);
      MockEventSource.instances[0].emitEvent({
        ...events[2],
        status: 'FAILED',
        summary: 'Koneksi ke Gemini timeout saat membandingkan pemasok.',
      });
    });

    const traceRegion = screen.getByRole('region', { name: /jejak penalaran agen ai/i });
    await waitFor(() => {
      expect(within(traceRegion).getByText(/langkah 1-2/i)).toBeInTheDocument();
      expect(within(traceRegion).getByRole('button', { name: /lanjutkan dari checkpoint \(retry\)/i })).toBeEnabled();
    });

    await user.click(within(traceRegion).getByRole('button', { name: /lanjutkan dari checkpoint \(retry\)/i }));

    await waitFor(() => {
      expect(state.calls.retryRun).toHaveLength(1);
      expect(state.calls.retryRun[0]).toEqual({ runId: 'run-101', token: 'demo-token-e2s1b' });
      expect(MockEventSource.instances).toHaveLength(2);
    });

    // Steps 1 and 2 must STILL show Selesai while retry stream resumes from step 3!
    expect(within(traceRegion).getAllByText('Selesai')).toHaveLength(2);

    state.hitlQueue = [retriedDraft];
    act(() => {
      MockEventSource.instances[1].emitEvent(events[2]);
      MockEventSource.instances[1].emitEvent(events[3]);
      MockEventSource.instances[1].emitEvent(events[4]);
    });

    await waitFor(() => {
      expect(screen.getByText(/BATCH-B-SLM-01/i)).toBeInTheDocument();
    });

    // Part B: Network drop (onerror) triggers GET /api/agent/runs/run-102 and auto-recovers INTERRUPTED_HITL without false alert
    await user.click(spikeBtn);
    await waitFor(() => expect(MockEventSource.instances).toHaveLength(3));
    act(() => {
      MockEventSource.instances[2].emitError();
    });

    await waitFor(() => {
      expect(state.calls.agentRunStatus).toEqual([{ runId: 'run-102' }]);
    });
    await waitFor(() => {
      expect(within(traceRegion).queryByRole('alert')).not.toBeInTheDocument();
      expect(screen.getByRole('button', { name: /jalankan simulasi lonjakan/i })).toBeEnabled();
    });
  });

  it('Tes 7: Invariant Read-Only & Kepala Dapur lock all advanced HITL buttons, and switching drafts resets form mode without stale input leaks', async () => {
    const user = userEvent.setup();
    const pendingA = makeHitlDraft({
      draft_id: 'draft-A',
      ingredient_name: 'Fillet Salmon Segar',
      proposed_po_qty: 5,
    });
    const pendingB = makeHitlDraft({
      draft_id: 'draft-B',
      ingredient_id: 'BHM-AYAM',
      ingredient_name: 'Dada Ayam Segar',
      proposed_po_qty: 3,
    });
    const staleC = makeHitlDraft({
      draft_id: 'draft-C',
      status: 'STALE_REPLAN_REQUIRED',
      badges: ['STALE_REPLAN_REQUIRED'],
      ingredient_name: 'Susu Segar Barista',
    });

    const { fetchMock, state } = createCommandFetchMock({
      sessionActive: false,
      hitlQueue: [pendingA, pendingB, staleC],
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    // Read-Only preview: Edit & Approve, Reject, and Stale Replan must all be disabled
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /edit & approve/i })).toBeDisabled();
      expect(screen.getByRole('button', { name: /^reject$/i })).toBeDisabled();
    });

    await user.click(screen.getByRole('tab', { name: /hitung ulang \(1\)/i }));
    expect(screen.getByRole('button', { name: /hitung ulang agen sekarang/i })).toBeDisabled();

    // Activate demo -> open Edit on draft-A -> type 15 -> switch to draft-B -> form resets cleanly with no input leak
    await user.click(screen.getAllByRole('button', { name: /aktifkan sesi demo \(1-klik\)/i })[0]);
    await user.click(screen.getByRole('tab', { name: /menunggu \(2\)/i }));

    await waitFor(() => expect(screen.getByRole('button', { name: /edit & approve/i })).toBeEnabled());
    await user.click(screen.getByRole('button', { name: /edit & approve/i }));

    const poInputA = (await screen.findByLabelText(/kuantitas po pemasok/i)) as HTMLInputElement;
    await user.clear(poInputA);
    await user.type(poInputA, '15');

    // Switch to draft-B in switcher list
    await user.click(screen.getByRole('button', { name: /Dada Ayam Segar/i }));

    // Form must reset back to VIEW mode (Edit button visible, form closed)
    await waitFor(() => {
      expect(screen.queryByLabelText(/kuantitas po pemasok/i)).not.toBeInTheDocument();
      expect(screen.getByRole('button', { name: /edit & approve/i })).toBeEnabled();
    });

    // Switching back to draft-A must remain in VIEW mode (no remembered Edit mode)
    await user.click(screen.getByRole('button', { name: /Fillet Salmon Segar/i }));
    await waitFor(() => {
      expect(screen.queryByLabelText(/kuantitas po pemasok/i)).not.toBeInTheDocument();
      expect(screen.getByRole('button', { name: /edit & approve/i })).toBeEnabled();
    });

    // Return to draft-B and open Edit -> must show draft-B's own qty (3), NOT 15 from draft-A
    await user.click(screen.getByRole('button', { name: /Dada Ayam Segar/i }));
    await user.click(screen.getByRole('button', { name: /edit & approve/i }));
    const poInputB = (await screen.findByLabelText(/kuantitas po pemasok/i)) as HTMLInputElement;
    expect(poInputB.value).toBe('3');

    // Switch role to Kepala Dapur and return to / -> all advanced buttons locked again
    await user.selectOptions(screen.getByLabelText(/role switcher/i), 'KITCHEN:CBG-B');
    await user.click(screen.getByRole('link', { name: /komando/i }));
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /edit & approve/i })).toBeDisabled();
      expect(screen.getByRole('button', { name: /^reject$/i })).toBeDisabled();
    });

    expect(state.calls.editApprove).toHaveLength(0);
    expect(state.calls.reject).toHaveLength(0);
    expect(state.calls.replan).toHaveLength(0);
  });

  it('Tes 8: Server 503 during Reject keeps HitlRejectForm open, preserves typed reason, and displays server error alert', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-e2s1b');

    const draft = makeHitlDraft({ draft_id: 'draft-reject-503', reject_count: 0 });
    const { fetchMock, state } = createCommandFetchMock({
      sessionActive: true,
      hitlQueue: [draft],
      rejectResponse: () =>
        jsonResponse(
          {
            code: 'SERVICE_UNAVAILABLE',
            message: 'Layanan AI sedang sibuk, silakan coba kirim penolakan lagi.',
          },
          503,
        ),
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    const rejectBtn = await screen.findByRole('button', { name: /^reject$/i });
    await waitFor(() => expect(rejectBtn).toBeEnabled());
    await user.click(rejectBtn);

    const typedReason = 'Pilih pemasok yang lebih dekat ke cabang pusat.';
    const reasonInput = screen.getByLabelText(/alasan koreksi/i) as HTMLTextAreaElement;
    await user.type(reasonInput, typedReason);
    await user.click(screen.getByRole('button', { name: /kirim penolakan & hitung ulang/i }));

    await waitFor(() => {
      expect(state.calls.reject).toHaveLength(1);
      expect(screen.getByRole('alert')).toHaveTextContent(
        /layanan ai sedang sibuk, silakan coba kirim penolakan lagi/i,
      );
    });

    // Form stays mounted and preserves typed reason text
    expect(screen.getByLabelText(/alasan koreksi/i)).toHaveValue(typedReason);
  });
});
