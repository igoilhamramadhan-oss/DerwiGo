import type { AgentTraceEvent } from '../types/api';
import { ApiError, parseErrorResponse } from './api';

export interface StreamAgentEventsOptions {
  url: string;
  sessionToken?: string | null;
  signal?: AbortSignal;
  onEvent: (event: AgentTraceEvent) => void;
}

const TERMINAL_STATUSES = new Set(['INTERRUPTED_HITL', 'FAILED']);

function extractEventPayload(rawBlock: string): string | null {
  const dataLines: string[] = [];
  for (const line of rawBlock.split('\n')) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith(':')) continue;
    if (trimmed.startsWith('data:')) {
      dataLines.push(trimmed.slice(5).trimStart());
    }
  }
  return dataLines.length > 0 ? dataLines.join('\n') : null;
}

function parseTraceEvent(payload: string): AgentTraceEvent {
  try {
    return JSON.parse(payload) as AgentTraceEvent;
  } catch {
    throw new ApiError(
      0,
      'SSE_PARSE_ERROR',
      'Format event aliran penalaran dari server tidak valid.',
    );
  }
}

/**
 * Consume FastAPI Server-Sent Events using fetch() + ReadableStream.
 * Avoids EventSource auto-reconnect loops and supports X-Demo-Session headers.
 */
export async function streamAgentEvents({
  url,
  sessionToken,
  signal,
  onEvent,
}: StreamAgentEventsOptions): Promise<void> {
  const headers: Record<string, string> = { Accept: 'text/event-stream' };
  if (sessionToken) {
    headers['X-Demo-Session'] = sessionToken;
  }

  const response = await fetch(url, {
    method: 'GET',
    headers,
    signal,
  });

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  if (!response.body) {
    throw new ApiError(
      response.status,
      'SSE_NO_BODY',
      'Server tidak mengirimkan aliran data Thought Trace.',
    );
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  let reachedTerminal = false;

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      buffer = buffer.replace(/\r\n/g, '\n');

      let separatorIndex = buffer.indexOf('\n\n');
      while (separatorIndex !== -1) {
        const block = buffer.slice(0, separatorIndex);
        buffer = buffer.slice(separatorIndex + 2);

        const payload = extractEventPayload(block);
        if (payload !== null) {
          const event = parseTraceEvent(payload);
          onEvent(event);
          if (TERMINAL_STATUSES.has(event.status)) {
            reachedTerminal = true;
            await reader.cancel().catch(() => {});
            return;
          }
        }

        separatorIndex = buffer.indexOf('\n\n');
      }
    }

    const trailing = extractEventPayload(buffer.replace(/\r\n/g, '\n'));
    if (trailing !== null) {
      const event = parseTraceEvent(trailing);
      onEvent(event);
      if (TERMINAL_STATUSES.has(event.status)) {
        reachedTerminal = true;
      }
    }

    if (!reachedTerminal) {
      throw new ApiError(
        0,
        'SSE_INCOMPLETE',
        'Aliran penalaran agen berhenti sebelum mencapai jeda keputusan HITL.',
      );
    }
  } finally {
    reader.releaseLock();
  }
}
