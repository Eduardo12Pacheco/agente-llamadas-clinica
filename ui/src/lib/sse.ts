import { useEffect, useRef, useState } from "react";
import { api, type CallEvent } from "./api";

/** D27 event names that the console consumes from the SSE stream. */
export const EVENT_TYPES = [
  "call.started",
  "call.state",
  "call.owner",
  "call.ended",
  "transcript.turn",
  "agent.sentence",
  "tool.call",
  "policy.decision",
  "identity.state",
  "approval.requested",
  "approval.decided",
  "approval.expired",
  "handoff.created",
  "latency.turn",
  "recording.state",
  "eval.progress",
] as const;

export interface EventStreamState {
  events: CallEvent[];
  connected: boolean;
}

const MAX_EVENTS = 500;

export function useEventStream(callId?: string, enabled = true): EventStreamState {
  const [events, setEvents] = useState<CallEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const seen = useRef<Set<number>>(new Set());
  const attempt = useRef(0);

  useEffect(() => {
    if (!enabled) return;
    let source: EventSource | null = null;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let disposed = false;

    const push = (event: CallEvent) => {
      if (seen.current.has(event.id)) return;
      seen.current.add(event.id);
      setEvents((current) => [...current, event].slice(-MAX_EVENTS));
    };

    const connect = () => {
      if (disposed) return;
      source = new EventSource(api.eventsUrl(callId));
      source.onopen = () => {
        attempt.current = 0;
        setConnected(true);
      };
      const listener = (message: MessageEvent<string>) => {
        try {
          push(JSON.parse(message.data) as CallEvent);
        } catch {
          // A malformed frame is dropped; the next event still updates the view.
        }
      };
      for (const type of EVENT_TYPES) source.addEventListener(type, listener as EventListener);
      source.addEventListener("message", listener as EventListener);
      source.onerror = () => {
        setConnected(false);
        source?.close();
        source = null;
        if (disposed) return;
        const delay = Math.min(15_000, 1_000 * 2 ** Math.min(attempt.current, 4));
        attempt.current += 1;
        timer = setTimeout(connect, delay);
      };
    };

    connect();
    return () => {
      disposed = true;
      setConnected(false);
      if (timer) clearTimeout(timer);
      source?.close();
    };
  }, [callId, enabled]);

  return { events, connected };
}
