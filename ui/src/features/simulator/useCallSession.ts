/** Client-side call session state machine for the voice simulator (S43). */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CallSocket,
  type CallSocketHandlers,
  type CallSocketOptions,
  type ServerCallEvent,
} from "../../audio/callSocket";
import { startCapture, type CaptureHandle } from "../../audio/capture";
import { PcmPlayer } from "../../audio/player";

export type SessionState =
  | "idle"
  | "connecting"
  | "listening"
  | "thinking"
  | "speaking"
  | "ended"
  | "error";

export interface SimLatency {
  turn: number;
  endpoint_ms: number;
  stt_ms: number;
  llm_first_token_ms: number;
  llm_total_ms: number;
  tts_first_chunk_ms: number;
  first_audio_ms: number;
}

export interface TranscriptEntry {
  id: number;
  role: "caller" | "agent" | "human";
  text: string;
  turn: number;
  latency: SimLatency | null;
}

export interface SessionError {
  code: "mic-denied" | "socket-closed" | "server";
  message?: string;
}

export interface PlaybackSink {
  enqueue: (frame: Int16Array) => void;
  clear: () => void;
}

export interface CallSessionDeps {
  capture?: (deviceId?: string) => Promise<CaptureHandle>;
  createSocket?: (handlers: CallSocketHandlers, options: CallSocketOptions) => CallSocket;
  createPlayer?: () => PlaybackSink;
}

const SERVER_STATES: Record<string, SessionState> = {
  idle: "idle",
  listening: "listening",
  thinking: "thinking",
  speaking: "speaking",
  on_hold: "thinking",
  handoff: "thinking",
};

function levelFromFrame(frame: Int16Array): number {
  let sum = 0;
  for (let index = 0; index < frame.length; index += 1) {
    const sample = (frame[index] ?? 0) / 32768;
    sum += sample * sample;
  }
  const rms = Math.sqrt(sum / Math.max(1, frame.length));
  const db = 20 * Math.log10(Math.max(rms, 1e-6));
  return Math.max(-60, Math.min(0, db));
}

export function useCallSession(deps: Partial<CallSessionDeps> = {}) {
  const captureFn = useMemo(() => deps.capture ?? startCapture, [deps.capture]);
  const createSocket = useMemo(
    () => deps.createSocket ?? ((handlers, options) => new CallSocket(handlers, options)),
    [deps.createSocket],
  );
  const createPlayer = useMemo(
    () => deps.createPlayer ?? (() => new PcmPlayer(new AudioContext())),
    [deps.createPlayer],
  );

  const [state, setState] = useState<SessionState>("idle");
  const [callId, setCallId] = useState<string | null>(null);
  const [startedAt, setStartedAt] = useState<string | null>(null);
  const [transcript, setTranscript] = useState<TranscriptEntry[]>([]);
  const [latestLatency, setLatestLatency] = useState<SimLatency | null>(null);
  const [degraded, setDegraded] = useState<string[]>([]);
  const [error, setError] = useState<SessionError | null>(null);
  const [muted, setMuted] = useState(false);
  const [levelDb, setLevelDb] = useState(-60);
  const [endedReason, setEndedReason] = useState<string | null>(null);
  const [inputDevice, setInputDevice] = useState("");

  const socketRef = useRef<CallSocket | null>(null);
  const captureRef = useRef<CaptureHandle | null>(null);
  const playerRef = useRef<PlaybackSink | null>(null);
  const mutedRef = useRef(false);
  const finishedRef = useRef(false);
  const nextEntryId = useRef(0);
  const stateRef = useRef<SessionState>("idle");

  const applyState = useCallback((next: SessionState) => {
    stateRef.current = next;
    setState(next);
  }, []);

  const teardown = useCallback(() => {
    captureRef.current?.stop();
    captureRef.current = null;
    playerRef.current?.clear();
    playerRef.current = null;
  }, []);

  const finish = useCallback(
    (next: SessionState, reason?: string) => {
      if (finishedRef.current) return;
      finishedRef.current = true;
      teardown();
      socketRef.current?.close();
      socketRef.current = null;
      if (reason) setEndedReason(reason);
      applyState(next);
    },
    [applyState, teardown],
  );

  const handleEvent = useCallback(
    (event: ServerCallEvent) => {
      switch (event.type) {
        case "ready":
          setCallId(event.call_id);
          setStartedAt(new Date().toISOString());
          setDegraded(event.degraded ?? []);
          if (stateRef.current === "connecting") applyState("listening");
          break;
        case "state": {
          const next = SERVER_STATES[event.value];
          if (next) applyState(next);
          break;
        }
        case "transcript":
          if (!event.text) break;
          setTranscript((current) => [
            ...current,
            {
              id: nextEntryId.current++,
              role: event.role,
              text: event.text,
              turn: event.turn,
              latency: null,
            },
          ]);
          break;
        case "latency": {
          const latency: SimLatency = {
            turn: event.turn,
            endpoint_ms: event.endpoint_ms,
            stt_ms: event.stt_ms,
            llm_first_token_ms: event.llm_first_token_ms,
            llm_total_ms: event.llm_total_ms,
            tts_first_chunk_ms: event.tts_first_chunk_ms,
            first_audio_ms: event.first_audio_ms,
          };
          setLatestLatency(latency);
          setTranscript((current) => {
            for (let index = current.length - 1; index >= 0; index -= 1) {
              const entry = current[index];
              if (entry && entry.role === "agent" && entry.turn === event.turn) {
                const updated = [...current];
                updated[index] = { ...entry, latency };
                return updated;
              }
            }
            return current;
          });
          break;
        }
        case "playback.clear":
          playerRef.current?.clear();
          break;
        case "ended":
          finish("ended", event.reason);
          break;
        case "error":
          setError({ code: "server", message: event.message });
          break;
      }
    },
    [applyState, finish],
  );

  const start = useCallback(
    async (scenario?: string) => {
      if (["connecting", "listening", "thinking", "speaking"].includes(stateRef.current)) {
        return;
      }
      finishedRef.current = false;
      setError(null);
      setDegraded([]);
      setTranscript([]);
      setLatestLatency(null);
      setEndedReason(null);
      setLevelDb(-60);
      setMuted(false);
      mutedRef.current = false;
      setCallId(null);
      setStartedAt(null);
      applyState("connecting");

      let capture: CaptureHandle;
      try {
        capture = await captureFn(inputDevice || undefined);
      } catch {
        setError({ code: "mic-denied" });
        applyState("error");
        return;
      }
      captureRef.current = capture;
      try {
        const player = createPlayer();
        playerRef.current = player;
        const socket = createSocket(
          {
            onEvent: handleEvent,
            onAudio: (frame) => player.enqueue(frame),
            onClose: () => {
              if (!finishedRef.current) {
                teardown();
                setError({ code: "socket-closed" });
                finishedRef.current = true;
                applyState("error");
              }
            },
          },
          { scenario: scenario ?? null, inputLabel: "browser" },
        );
        socketRef.current = socket;
        capture.onFrame((frame) => {
          setLevelDb(levelFromFrame(frame));
          if (!mutedRef.current) socket.sendAudio(frame);
        });
      } catch {
        teardown();
        setError({ code: "socket-closed" });
        applyState("error");
      }
    },
    [applyState, captureFn, createPlayer, createSocket, handleEvent, inputDevice, teardown],
  );

  const hangup = useCallback(() => {
    if (!socketRef.current) return;
    socketRef.current.hangup();
    finish("ended", "hangup");
  }, [finish]);

  const toggleMute = useCallback(() => {
    const next = !mutedRef.current;
    mutedRef.current = next;
    setMuted(next);
    socketRef.current?.setMuted(next);
  }, []);

  const sendDtmf = useCallback((digit: string) => {
    socketRef.current?.sendDtmf(digit);
  }, []);

  const sendText = useCallback((text: string) => {
    socketRef.current?.sendText(text);
  }, []);

  useEffect(() => {
    return () => {
      finishedRef.current = true;
      captureRef.current?.stop();
      playerRef.current?.clear();
      socketRef.current?.close();
    };
  }, []);

  const active = ["connecting", "listening", "thinking", "speaking"].includes(state);

  return {
    state,
    callId,
    startedAt,
    transcript,
    latestLatency,
    degraded,
    error,
    muted,
    levelDb,
    endedReason,
    inputDevice,
    active,
    setInputDevice,
    start,
    hangup,
    toggleMute,
    sendDtmf,
    sendText,
  };
}
