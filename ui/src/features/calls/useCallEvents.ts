import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { queryKeys } from "../../lib/query";
import { useEventStream } from "../../lib/sse";

/** Subscribe to the SSE stream and refresh the affected queries in place. */
export function useCallEvents(callId?: string) {
  const client = useQueryClient();
  const { events, connected } = useEventStream(callId);
  const lastRef = useRef<number | null>(null);

  useEffect(() => {
    const last = events.at(-1);
    if (!last || last.id === lastRef.current) return;
    lastRef.current = last.id;
    const refreshesList = !last.call_id || last.call_id === callId;
    if (refreshesList) void client.invalidateQueries({ queryKey: ["calls"] });
    if (callId && last.call_id === callId) {
      void client.invalidateQueries({ queryKey: queryKeys.call(callId) });
    }
  }, [callId, client, events]);

  return { events, connected };
}
