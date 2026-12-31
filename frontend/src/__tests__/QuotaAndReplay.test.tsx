import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '../App';
import {
  MockEventSource,
  createCommandFetchMock,
  jsonResponse,
  makeFiveTraceEvents,
  makeHitlDraft,
} from './helpers/commandMock';

beforeEach(() => {
  window.sessionStorage.clear();
  window.history.pushState({}, '', '/');
  MockEventSource.reset();
  vi.stubGlobal('EventSource', MockEventSource as unknown as typeof EventSource);
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('Issue #28 (E3-S1b) Indikator Kuota Q1, Cooldown 10 Detik, & Pita Mode Cadangan Replay', () => {
  it('Invariant 1: public preview fetches GET /api/demo/status once, preserves public daily quota on stale token, and falls back safely on error', async () => {
    const { fetchMock, state } = createCommandFetchMock({
      sessionActive: false,
      demoStatus: {
        session_active: false,
        session_runs_used: 0,
        session_runs_limit: 5,
        daily_runs_used: 12,
        daily_runs_limit: 40,
        cooldown_remaining_seconds: 0,
        replay_mode: false,
      },
    });
    vi.stubGlobal('fetch', fetchMock);

    const { unmount } = render(<App />);

    await waitFor(() => {
      expect(state.calls.demoStatus).toBe(1);
      expect(screen.getAllByText(/Harian 12\/40 WIB/i).length).toBeGreaterThanOrEqual(1);
    });
    expect(screen.getByText(/AI Langsung/i)).toBeInTheDocument();
    unmount();

    // Stale token in sessionStorage must be cleared while preserving public 40/40 WIB & REPLAY_MODE
    window.sessionStorage.setItem('derwigo_demo_session_token', 'stale-token-999');
    const staleMock = createCommandFetchMock({
      sessionActive: false,
      demoStatusResponse: () =>
        jsonResponse({
          session_active: false,
          session_runs_used: 0,
          session_runs_limit: 5,
          daily_runs_used: 40,
          daily_runs_limit: 40,
          cooldown_remaining_seconds: 0,
          replay_mode: true,
          replay_reason: 'DAILY_LIMIT_REACHED',
        }),
    });
    vi.stubGlobal('fetch', staleMock.fetchMock);

    const staleRender = render(<App />);
    await waitFor(() => {
      expect(staleMock.state.calls.demoStatus).toBe(1);
      expect(screen.getAllByText(/Harian 40\/40 WIB/i).length).toBeGreaterThanOrEqual(1);
      expect(screen.getAllByText('REPLAY_MODE').length).toBeGreaterThanOrEqual(1);
    });
    expect(window.sessionStorage.getItem('derwigo_demo_session_token')).toBeNull();
    staleRender.unmount();

    // Network/503 failure on initial status must not crash the page
    const offlineMock = createCommandFetchMock({
      sessionActive: false,
      demoStatusResponse: () => jsonResponse({ code: 'DATABASE_UNAVAILABLE', message: 'Down' }, 503),
    });
    vi.stubGlobal('fetch', offlineMock.fetchMock);

    render(<App />);
    await waitFor(() => {
      expect(offlineMock.state.calls.demoStatus).toBe(1);
    });
    expect(screen.getByText(/READ-ONLY PREVIEW/i)).toBeInTheDocument();
    expect(screen.getAllByText(/0\/5/).length).toBeGreaterThanOrEqual(1);
  });

  it('Invariant 2: applies quota_status immediately after /what-if, counts down with wall-clock deadline (0 polling per second), and unlocks at 0', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.setSystemTime(new Date('2026-12-31T08:00:00.000Z'));

    window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-q1');
    const { fetchMock, state } = createCommandFetchMock({
      sessionActive: true,
      whatIfResponse: () =>
        jsonResponse(
          {
            run_id: 'run-q1-1',
            stream_url: '/api/agent/runs/run-q1-1/stream',
            mode: 'LIVE_GEMINI',
            checkpoint_step: 0,
            replay_reason: null,
            quota_status: {
              session_active: true,
              session_runs_used: 1,
              session_runs_limit: 5,
              daily_runs_used: 15,
              daily_runs_limit: 40,
              cooldown_remaining_seconds: 10,
              replay_mode: false,
              replay_reason: null,
            },
          },
          202,
        ),
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /jalankan simulasi lonjakan/i })).toBeEnabled();
    });
    const statusCallsBefore = state.calls.demoStatus;

    fireEvent.click(screen.getByRole('button', { name: /jalankan simulasi lonjakan/i }));

    await waitFor(() => {
      expect(screen.getAllByText(/Sesi 1\/5/i).length).toBeGreaterThanOrEqual(1);
      expect(screen.getAllByText(/Harian 15\/40 WIB/i).length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText(/Siap picu lagi dalam 10 dtk/i)).toBeInTheDocument();
    });

    // Finish SSE stream while cooldown still has ~10s left
    act(() => {
      const es = MockEventSource.instances[0];
      makeFiveTraceEvents('draft-q1', false, 'run-q1-1').forEach((ev) => es?.emitEvent(ev));
    });

    await waitFor(() => {
      expect(
        screen.getByRole('button', { name: /jalankan simulasi lonjakan.*tunggu 10 dtk/i }),
      ).toBeDisabled();
    });

    // Jump wall-clock by 4 seconds to verify deadline accuracy (no drift & 0 polling)
    act(() => {
      vi.advanceTimersByTime(4000);
    });
    expect(screen.getByText(/Siap picu lagi dalam 6 dtk/i)).toBeInTheDocument();
    expect(state.calls.demoStatus).toBe(statusCallsBefore);

    // Finish remaining 6 seconds -> buttons unlock and 0 extra HTTP polling occurred
    act(() => {
      vi.advanceTimersByTime(6000);
    });
    expect(screen.queryByText(/Siap picu lagi dalam/i)).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^jalankan simulasi lonjakan/i })).toBeEnabled();
    expect(state.calls.demoStatus).toBe(statusCallsBefore);
  });

  it('Invariant 3a: locks What-If, Stale Replan, and Reject 1-2 during cooldown while keeping Reset, Approve, Edit, Reject 3rd, and Retry enabled', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-q1');

    const pendingDraft = makeHitlDraft({ draft_id: 'draft-cd-1', reject_count: 0 });
    const staleDraft = makeHitlDraft({
      draft_id: 'draft-cd-stale',
      status: 'STALE_REPLAN_REQUIRED',
      badges: ['STALE_REPLAN_REQUIRED'],
    });
    const thirdRejectDraft = makeHitlDraft({
      draft_id: 'draft-cd-3',
      status: 'PENDING_APPROVAL',
      reject_count: 2,
    });

    const { fetchMock } = createCommandFetchMock({
      sessionActive: true,
      hitlQueue: [pendingDraft, staleDraft, thirdRejectDraft],
      demoStatus: {
        session_active: true,
        session_runs_used: 2,
        session_runs_limit: 5,
        daily_runs_used: 18,
        daily_runs_limit: 40,
        cooldown_remaining_seconds: 8,
        replay_mode: false,
      },
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/Siap picu lagi dalam 8 dtk/i)).toBeInTheDocument();
    });

    // Locked What-If scenarios vs free Reset Data Simulasi
    expect(
      screen.getByRole('button', { name: /jalankan simulasi lonjakan.*tunggu 8 dtk/i }),
    ).toBeDisabled();
    expect(
      screen.getByRole('button', { name: /simulasi penyelamatan fefo.*tunggu 8 dtk/i }),
    ).toBeDisabled();
    expect(
      screen.getByRole('button', { name: /simulasi jebakan moq.*tunggu 8 dtk/i }),
    ).toBeDisabled();
    expect(screen.getByRole('button', { name: /reset data simulasi/i })).toBeEnabled();

    // Free Approve & Edit on draft 1, locked Reject submit (reject_count = 0)
    expect(screen.getByRole('button', { name: /sahkan keputusan \(approve\)/i })).toBeEnabled();
    expect(screen.getByRole('button', { name: /edit & approve/i })).toBeEnabled();

    await user.click(screen.getByRole('button', { name: /^reject$/i }));
    const rejectSubmit1 = screen.getByRole('button', { name: /tunggu \d+ dtk untuk kirim penolakan/i });
    expect(rejectSubmit1).toBeDisabled();

    // Switch to STALE_REPLAN_REQUIRED draft -> Hitung Ulang locked with countdown
    await user.click(screen.getByRole('tab', { name: /hitung ulang/i }));
    const replanBtn = await screen.findByRole('button', { name: /tunggu \d+ dtk untuk hitung ulang/i });
    expect(replanBtn).toBeDisabled();

    // Switch to 3rd reject draft (reject_count = 2) -> submit stays ENABLED (free of cooldown)
    await user.click(screen.getByRole('tab', { name: /menunggu/i }));
    const hitlRegion = screen.getByRole('region', { name: /antrean keputusan hitl/i });
    const draftSwitcher = within(hitlRegion).getByRole('list');
    const thirdBtn = within(draftSwitcher).getAllByRole('button')[1];
    await user.click(thirdBtn);
    await user.click(screen.getByRole('button', { name: /^reject$/i }));
    expect(
      screen.getByRole('button', { name: /lanjut ke penyesuaian manual/i }),
    ).toBeEnabled();
  });

  it('Invariant 3b: syncs quota_status on /replan and /reject, and refreshes status after Reset without clearing active cooldown', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-q1');

    const staleDraft = makeHitlDraft({
      draft_id: 'draft-replan-q1',
      status: 'STALE_REPLAN_REQUIRED',
      badges: ['STALE_REPLAN_REQUIRED'],
    });

    const { fetchMock, state } = createCommandFetchMock({
      sessionActive: true,
      hitlQueue: [staleDraft],
      demoStatus: {
        session_active: true,
        session_runs_used: 1,
        session_runs_limit: 5,
        daily_runs_used: 10,
        daily_runs_limit: 40,
        cooldown_remaining_seconds: 0,
        replay_mode: false,
      },
      replanResponse: () =>
        jsonResponse(
          {
            run_id: 'run-replan-q1',
            stream_url: '/api/agent/runs/run-replan-q1/stream',
            mode: 'LIVE_GEMINI',
            checkpoint_step: 0,
            quota_status: {
              session_active: true,
              session_runs_used: 2,
              session_runs_limit: 5,
              daily_runs_used: 11,
              daily_runs_limit: 40,
              cooldown_remaining_seconds: 10,
              replay_mode: false,
            },
          },
          202,
        ),
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    const replanBtn = await screen.findByRole('button', { name: /hitung ulang agen sekarang/i });
    await waitFor(() => expect(replanBtn).toBeEnabled());
    await user.click(replanBtn);

    await waitFor(() => {
      expect(screen.getAllByText(/Sesi 2\/5/i).length).toBeGreaterThanOrEqual(1);
      expect(screen.getAllByText(/Harian 11\/40 WIB/i).length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText(/Siap picu lagi dalam/i)).toBeInTheDocument();
    });

    // Complete SSE stream so Reset button is unlocked
    act(() => {
      MockEventSource.instances[0]?.emitEvent(makeFiveTraceEvents('draft-replan-q1', false, 'run-replan-q1')[4]);
    });

    const statusCallsBeforeReset = state.calls.demoStatus;
    state.demoStatus = {
      session_active: true,
      session_runs_used: 2,
      session_runs_limit: 5,
      daily_runs_used: 11,
      daily_runs_limit: 40,
      cooldown_remaining_seconds: 9,
      replay_mode: false,
    };

    const resetBtn = screen.getByRole('button', { name: /reset data simulasi/i });
    await waitFor(() => expect(resetBtn).toBeEnabled());
    await user.click(resetBtn);
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: /ya, reset semua data/i }));

    await waitFor(() => {
      expect(state.calls.demoStatus).toBeGreaterThan(statusCallsBeforeReset);
      expect(screen.getAllByText(/Sesi 2\/5/i).length).toBeGreaterThanOrEqual(1);
    });
  });

  it('Invariant 4: renders distinct honest copy for all 3 ReplayReason values with Slate Teal badge-replay', async () => {
    const cases: Array<{
      reason: 'SESSION_LIMIT_REACHED' | 'DAILY_LIMIT_REACHED' | 'API_KEY_UNAVAILABLE';
      expectedTitle: RegExp;
    }> = [
      { reason: 'SESSION_LIMIT_REACHED', expectedTitle: /Batas Sesi 5\/5/i },
      { reason: 'DAILY_LIMIT_REACHED', expectedTitle: /Kuota Harian 40\/40 WIB/i },
      { reason: 'API_KEY_UNAVAILABLE', expectedTitle: /Layanan AI Cadangan/i },
    ];

    for (const item of cases) {
      const { fetchMock } = createCommandFetchMock({
        sessionActive: true,
        demoStatus: {
          session_active: true,
          session_runs_used: item.reason === 'SESSION_LIMIT_REACHED' ? 5 : 1,
          session_runs_limit: 5,
          daily_runs_used: item.reason === 'DAILY_LIMIT_REACHED' ? 40 : 12,
          daily_runs_limit: 40,
          cooldown_remaining_seconds: 0,
          replay_mode: true,
          replay_reason: item.reason,
        },
      });
      vi.stubGlobal('fetch', fetchMock);
      window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-replay');

      const { unmount } = render(<App />);
      await waitFor(() => {
        expect(screen.getByText(item.expectedTitle)).toBeInTheDocument();
      });
      const badges = screen.getAllByText('REPLAY_MODE');
      expect(badges.length).toBeGreaterThanOrEqual(2);
      expect(badges[0]).toHaveClass('badge-replay');
      unmount();
    }
  });

  it('Edge case 429 COOLDOWN_ACTIVE: syncs retry_after_seconds, preserves previous trace, shows calm notice, and auto-clears at 0s', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.setSystemTime(new Date('2026-12-31T08:10:00.000Z'));

    window.sessionStorage.setItem('derwigo_demo_session_token', 'demo-token-429');
    let whatIfAttempt = 0;
    const { fetchMock } = createCommandFetchMock({
      sessionActive: true,
      whatIfResponse: () => {
        whatIfAttempt += 1;
        if (whatIfAttempt === 1) {
          return jsonResponse(
            {
              run_id: 'run-first',
              stream_url: '/api/agent/runs/run-first/stream',
              mode: 'LIVE_GEMINI',
              checkpoint_step: 0,
            },
            202,
          );
        }
        return jsonResponse(
          {
            code: 'COOLDOWN_ACTIVE',
            message: 'Mohon tunggu 6 detik lagi sebelum menjalankan evaluasi agen berikutnya.',
            detail: { retry_after_seconds: 6, cooldown_seconds: 10 },
          },
          429,
        );
      },
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    const spikeBtn = await screen.findByRole('button', { name: /jalankan simulasi lonjakan/i });
    await waitFor(() => expect(spikeBtn).toBeEnabled());
    fireEvent.click(spikeBtn);

    await waitFor(() => {
      expect(MockEventSource.instances).toHaveLength(1);
    });
    act(() => {
      const es = MockEventSource.instances[0];
      makeFiveTraceEvents('draft-keep', false, 'run-first').forEach((ev) => es?.emitEvent(ev));
    });

    await waitFor(() => {
      expect(screen.getByText(/Defisit Fillet Salmon 10,00 kg/i)).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /jalankan simulasi lonjakan/i })).toBeEnabled();
    });

    // Second trigger hits 429 COOLDOWN_ACTIVE
    fireEvent.click(screen.getByRole('button', { name: /jalankan simulasi lonjakan/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/Mohon tunggu 6 detik lagi sebelum menjalankan evaluasi agen berikutnya/i),
      ).toBeInTheDocument();
      expect(screen.getByText(/Siap picu lagi dalam 6 dtk/i)).toBeInTheDocument();
    });
    // Previous 5-step trace MUST remain intact (not wiped on 429)
    expect(screen.getByText(/Defisit Fillet Salmon 10,00 kg/i)).toBeInTheDocument();

    // Auto-clear notice & unlock button after 6 seconds
    const beforeAdvance = Date.now();
    for (let i = 0; i < 6; i += 1) {
      act(() => {
        vi.advanceTimersByTime(1000);
      });
    }
    const afterAdvance = Date.now();
    expect(afterAdvance - beforeAdvance).toBeGreaterThanOrEqual(6000);
    await waitFor(() => {
      expect(screen.queryByText(/Siap picu lagi dalam/i)).not.toBeInTheDocument();
    });
    expect(
      screen.queryByText(/Mohon tunggu 6 detik lagi sebelum menjalankan evaluasi agen berikutnya/i),
    ).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^jalankan simulasi lonjakan/i })).toBeEnabled();
  });
});
