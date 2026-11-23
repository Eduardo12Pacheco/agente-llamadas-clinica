/** Typed client for `/api/v1/ws/call` (D13). */

export const CALL_FRAME_BYTES = 640;
const CALL_FRAME_SAMPLES = 320;

export type SimState = "idle" | "listening" | "thinking" | "speaking";

export interface ReadyEvent {
  type: "ready";
  call_id: string;
  frame_ms: number;
  sample_rate: number;
  degraded?: string[];
}

export interface StateEvent {
  type: "state";
  value: string;
}

export interface TranscriptEvent {
  type: "transcript";
  role: "caller" | "agent" | "human";
  text: string;
  final: boolean;
  turn: number;
}

export interface LatencyEvent {
  type: "latency";
  turn: number;
  endpoint_ms: number;
  stt_ms: number;
  llm_first_token_ms: number;
  llm_total_ms: number;
  tts_first_chunk_ms: number;
  first_audio_ms: number;
}

export interface PlaybackClearEvent {
  type: "playback.clear";
}

export interface EndedEvent {
  type: "ended";
  reason: string;
}

export interface ServerErrorEvent {
  type: "error";
  code: string;
  message: string;
}

export type ServerCallEvent =
  | ReadyEvent
  | StateEvent
  | TranscriptEvent
  | LatencyEvent
  | PlaybackClearEvent
  | EndedEvent
  | ServerErrorEvent;

export interface CallSocketHandlers {
  onEvent: (event: ServerCallEvent) => void;
  onAudio: (frame: Int16Array) => void;
  onClose: (reason: string) => void;
}

export interface CallSocketOptions {
  url?: string;
  scenario?: string | null;
  inputLabel?: string;
  factory?: (url: string) => WebSocket;
}

export function callSocketUrl(): string {
  const scheme = window.location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${window.location.host}/api/v1/ws/call`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function asString(value: unknown, fallback = ""): string {
  if (typeof value === "string") return value;
  if (typeof value === "number") return String(value);
  return fallback;
}

export function parseServerEvent(raw: string): ServerCallEvent | null {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!isRecord(parsed) || typeof parsed.type !== "string") return null;
  switch (parsed.type) {
    case "ready":
      return {
        type: "ready",
        call_id: asString(parsed.call_id),
        frame_ms: Number(parsed.frame_ms ?? 20),
        sample_rate: Number(parsed.sample_rate ?? 16000),
        degraded: Array.isArray(parsed.degraded) ? parsed.degraded.map(String) : [],
      };
    case "state":
      return { type: "state", value: asString(parsed.value) };
    case "transcript":
      return {
        type: "transcript",
        role:
          parsed.role === "caller" || parsed.role === "human" ? parsed.role : "agent",
        text: asString(parsed.text),
        final: parsed.final !== false,
        turn: Number(parsed.turn ?? 0),
      };
    case "latency":
      return {
        type: "latency",
        turn: Number(parsed.turn ?? 0),
        endpoint_ms: Number(parsed.endpoint_ms ?? 0),
        stt_ms: Number(parsed.stt_ms ?? 0),
        llm_first_token_ms: Number(parsed.llm_first_token_ms ?? 0),
        llm_total_ms: Number(parsed.llm_total_ms ?? 0),
        tts_first_chunk_ms: Number(parsed.tts_first_chunk_ms ?? 0),
        first_audio_ms: Number(parsed.first_audio_ms ?? 0),
      };
    case "playback.clear":
      return { type: "playback.clear" };
    case "ended":
      return { type: "ended", reason: asString(parsed.reason, "ended") };
    case "error":
      return {
        type: "error",
        code: asString(parsed.code, "error"),
        message: asString(parsed.message),
      };
    default:
      return null;
  }
}

export class CallSocket {
  private readonly socket: WebSocket;
  private startSent = false;

  constructor(
    private readonly handlers: CallSocketHandlers,
    private readonly options: CallSocketOptions = {},
  ) {
    const factory =
      options.factory ?? ((url: string): WebSocket => new WebSocket(url));
    this.socket = factory(options.url ?? callSocketUrl());
    this.socket.binaryType = "arraybuffer";
    this.socket.onopen = () => {
      this.sendStart();
    };
    this.socket.onmessage = (message: MessageEvent<unknown>) => {
      if (message.data instanceof ArrayBuffer) {
        if (message.data.byteLength !== CALL_FRAME_BYTES) return;
        this.handlers.onAudio(new Int16Array(message.data));
        return;
      }
      if (typeof message.data === "string") {
        const event = parseServerEvent(message.data);
        if (event) this.handlers.onEvent(event);
      }
    };
    this.socket.onclose = () => {
      this.handlers.onClose("socket-closed");
    };
    this.socket.onerror = () => {
      // The close handler reports the error once; no reconnect is attempted.
    };
  }

  private send(payload: unknown): void {
    if (this.socket.readyState !== 1) return;
    this.socket.send(JSON.stringify(payload));
  }

  private sendStart(): void {
    if (this.startSent) return;
    this.startSent = true;
    this.send({
      type: "start",
      scenario: this.options.scenario ?? null,
      input_label: this.options.inputLabel ?? "browser",
    });
  }

  sendAudio(frame: Int16Array): void {
    if (this.socket.readyState !== 1) return;
    if (frame.length !== CALL_FRAME_SAMPLES) return;
    const bytes = new Uint8Array(frame.buffer, frame.byteOffset, frame.byteLength).slice();
    this.socket.send(bytes.buffer);
  }

  sendDtmf(digit: string): void {
    this.send({ type: "dtmf", digit });
  }

  sendText(text: string): void {
    this.send({ type: "text", text });
  }

  setMuted(muted: boolean): void {
    this.send({ type: "mute", muted });
  }

  hangup(): void {
    this.send({ type: "hangup" });
  }

  close(): void {
    this.socket.close();
  }
}
