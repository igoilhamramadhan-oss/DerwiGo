import { afterEach, describe, expect, it, vi } from 'vitest';

import { ApiError } from '../lib/api';
import { streamAgentEvents } from '../lib/sse';
import type { AgentTraceEvent } from '../types/api';

function makeSseResponse(chunks: string[], status = 200): Response {
  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
      }
      controller.close();
    },
  });
  return new Response(stream, {
    status,
    headers: { 'Content-Type': 'text/event-stream' },
  });
}

function makeEvent(overrides: Partial<AgentTraceEvent> = {}): AgentTraceEvent {
  return {
    run_id: '11111111-1111-1111-1111-111111111111',
    step_index: 1,
    tool_name: 'audit_inventory_and_pos',
    status: 'COMPLETED',
    summary: 'Audit burn rate & batch FEFO selesai.',
    tool_output: null,
    draft_id: null,
    replay_mode: false,
    timestamp: '2026-12-30T00:00:00Z',
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe('streamAgentEvents SSE parser (adopted from PR #17)', () => {
  it('parses JSON split across chunks, normalizes CRLF, and ignores comment lines', async () => {
    const first = makeEvent({ step_index: 1, status: 'COMPLETED' });
    const terminal = makeEvent({
      step_index: 5,
      tool_name: 'stage_operational_drafts',
      status: 'INTERRUPTED_HITL',
      draft_id: '22222222-2222-2222-2222-222222222222',
    });

    const firstJson = JSON.stringify(first);
    const half = Math.floor(firstJson.length / 2);
    const fetchMock = vi.fn().mockResolvedValue(
      makeSseResponse([
        ': keep-alive\r\n\r\n',
        `data: ${firstJson.slice(0, half)}`,
        `${firstJson.slice(half)}\r\n\r\n`,
        `data: ${JSON.stringify(terminal)}\r\n\r\n`,
      ]),
    );
    vi.stubGlobal('fetch', fetchMock);

    const received: AgentTraceEvent[] = [];
    await streamAgentEvents({
      url: 'http://localhost:8000/api/agent/runs/11111111-1111-1111-1111-111111111111/stream',
      sessionToken: 'demo-token-abc',
      onEvent: (event) => received.push(event),
    });

    expect(received).toHaveLength(2);
    expect(received[0].tool_name).toBe('audit_inventory_and_pos');
    expect(received[1].status).toBe('INTERRUPTED_HITL');
    expect(received[1].draft_id).toBe('22222222-2222-2222-2222-222222222222');

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(init.headers);
    expect(headers.get('Accept')).toBe('text/event-stream');
    expect(headers.get('X-Demo-Session')).toBe('demo-token-abc');
  });

  it('parses multiple events delivered in a single chunk', async () => {
    const e1 = makeEvent({ step_index: 1, tool_name: 'audit_inventory_and_pos' });
    const e2 = makeEvent({
      step_index: 5,
      tool_name: 'stage_operational_drafts',
      status: 'INTERRUPTED_HITL',
    });

    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          makeSseResponse([`data: ${JSON.stringify(e1)}\n\ndata: ${JSON.stringify(e2)}\n\n`]),
        ),
    );

    const received: AgentTraceEvent[] = [];
    await streamAgentEvents({
      url: 'http://localhost:8000/api/agent/runs/test/stream',
      onEvent: (event) => received.push(event),
    });

    expect(received.map((item) => item.step_index)).toEqual([1, 5]);
  });

  it('throws ApiError with HTTP 429 on JSON quota exceeded response', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            code: 'QUOTA_COOLDOWN',
            message: 'Tunggu cooldown 10 detik sebelum memicu ulang.',
          }),
          { status: 429, headers: { 'Content-Type': 'application/json' } },
        ),
      ),
    );

    await expect(
      streamAgentEvents({
        url: 'http://localhost:8000/api/agent/runs/test/stream',
        onEvent: () => {},
      }),
    ).rejects.toMatchObject({
      name: 'ApiError',
      status: 429,
    });
  });

  it('throws ApiError safely without SyntaxError when proxy returns HTML 502', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response('<html><body>502 Bad Gateway</body></html>', {
          status: 502,
          headers: { 'Content-Type': 'text/html' },
        }),
      ),
    );

    try {
      await streamAgentEvents({
        url: 'http://localhost:8000/api/agent/runs/test/stream',
        onEvent: () => {},
      });
      expect.fail('Expected ApiError to be thrown');
    } catch (error) {
      expect(error).toBeInstanceOf(ApiError);
      const apiError = error as ApiError;
      expect(apiError.status).toBe(502);
      expect(apiError.message).not.toMatch(/Unexpected token/i);
    }
  });

  it('throws ApiError when stream closes before reaching terminal state', async () => {
    const partial = makeEvent({ step_index: 2, tool_name: 'evaluate_internal_transfer' });
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(makeSseResponse([`data: ${JSON.stringify(partial)}\n\n`])),
    );

    await expect(
      streamAgentEvents({
        url: 'http://localhost:8000/api/agent/runs/test/stream',
        onEvent: () => {},
      }),
    ).rejects.toBeInstanceOf(ApiError);
  });

  it('propagates AbortError when AbortController cancels active stream', async () => {
    const controller = new AbortController();
    const fetchMock = vi.fn().mockImplementation((_url: string, init?: RequestInit) => {
      return new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => {
          reject(new DOMException('Aborted', 'AbortError'));
        });
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const promise = streamAgentEvents({
      url: 'http://localhost:8000/api/agent/runs/test/stream',
      signal: controller.signal,
      onEvent: () => {},
    });

    controller.abort();
    await expect(promise).rejects.toMatchObject({ name: 'AbortError' });
  });
});
