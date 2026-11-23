import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { CallSocket, CallSocketHandlers, CallSocketOptions, ServerCallEvent } from "../../audio/callSocket";
import type { CaptureHandle } from "../../audio/capture";
import { useCallSession, type PlaybackSink } from "./useCallSession";

class FakeSocket {
  sent: unknown[] = [];
  audio: Int16Array[] = [];
  muted: boolean | null = null;
  dtmf: string[] = [];
  text: string[] = [];
  hangupSent = false;
  closed = false;

  constructor(
    readonly handlers: CallSocketHandlers,
    readonly options: CallSocketOptions,
  ) {}

  emit(event: ServerCallEvent): void {
    this.handlers.onEvent(event);
  }

  emitClose(): void {
    this.handlers.onClose("socket-closed");
  }

  sendAudio(frame: Int16Array): void {
    this.audio.push(frame);
  }

  sendDtmf(digit: string): void {
    this.dtmf.push(digit);
  }

  sendText(text: string): void {
    this.text.push(text);
  }

  setMuted(muted: boolean): void {
    this.muted = muted;
  }

  hangup(): void {
    this.hangupSent = true;
  }

  close(): void {
    this.closed = true;
  }
}

interface FakeCapture {
  handle: CaptureHandle & { emitFrame: (frame: Int16Array) => void; stopped: boolean };
  capture: ReturnType<typeof vi.fn>;
}

function fakeCapture(): FakeCapture {
  let listener: ((frame: Int16Array) => void) | null = null;
  const handle = {
    stream: {} as MediaStream,
    node: {} as AudioWorkletNode,
    stopped: false,
    stop: () => {
      handle.stopped = true;
    },
    onFrame: (callback: (frame: Int16Array) => void) => {
      listener = callback;
      return () => {
        listener = null;
      };
    },
    emitFrame: (frame: Int16Array) => listener?.(frame),
  };
  return {
    handle,
    capture: vi.fn(() => Promise.resolve(handle as unknown as CaptureHandle)),
  };
}

function fakePlayer(): PlaybackSink & { frames: Int16Array[]; cleared: boolean } {
  const player = {
    frames: [] as Int16Array[],
    cleared: false,
    enqueue: (frame: Int16Array) => {
      player.frames.push(frame);
    },
    clear: () => {
      player.cleared = true;
    },
  };
  return player;
}

function setup(options: { capture?: ReturnType<typeof vi.fn> } = {}) {
  const capture = options.capture ?? fakeCapture().capture;
  const sockets: FakeSocket[] = [];
  const player = fakePlayer();
  const hook = renderHook(() =>
    useCallSession({
      capture: capture as unknown as (deviceId?: string) => Promise<CaptureHandle>,
      createSocket: (handlers, opts) => {
        const socket = new FakeSocket(handlers, opts);
        sockets.push(socket);
        return socket as unknown as CallSocket;
      },
      createPlayer: () => player,
    }),
  );
  return { ...hook, sockets, player, capture };
}

describe("useCallSession", () => {
  it("goes idle → connecting → listening and follows server states", async () => {
    const { result, sockets, capture } = setup();
    expect(result.current.state).toBe("idle");
    await act(async () => {
      await result.current.start();
    });
    expect(capture).toHaveBeenCalledTimes(1);
    expect(result.current.state).toBe("connecting");
    const socket = sockets[0];
    expect(socket?.options.scenario).toBeNull();
    act(() => {
      socket?.emit({
        type: "ready",
        call_id: "call-1",
        frame_ms: 20,
        sample_rate: 16000,
        degraded: ["stt"],
      });
    });
    expect(result.current.callId).toBe("call-1");
    expect(result.current.state).toBe("listening");
    expect(result.current.degraded).toEqual(["stt"]);
    act(() => socket?.emit({ type: "state", value: "thinking" }));
    expect(result.current.state).toBe("thinking");
    act(() => socket?.emit({ type: "state", value: "speaking" }));
    expect(result.current.state).toBe("speaking");
    act(() => socket?.emit({ type: "state", value: "listening" }));
    expect(result.current.state).toBe("listening");
  });

  it("collects transcripts and attaches latency to the agent turn", async () => {
    const { result, sockets } = setup();
    await act(async () => {
      await result.current.start();
    });
    const socket = sockets[0];
    act(() => {
      socket?.emit({ type: "state", value: "listening" });
      socket?.emit({
        type: "transcript",
        role: "caller",
        text: "Quiero una cita",
        final: true,
        turn: 1,
      });
      socket?.emit({
        type: "transcript",
        role: "agent",
        text: "Con gusto",
        final: true,
        turn: 1,
      });
      socket?.emit({
        type: "latency",
        turn: 1,
        endpoint_ms: 700,
        stt_ms: 400,
        llm_first_token_ms: 100,
        llm_total_ms: 600,
        tts_first_chunk_ms: 180,
        first_audio_ms: 980,
      });
    });
    await waitFor(() => expect(result.current.transcript).toHaveLength(2));
    expect(result.current.transcript[0]?.role).toBe("caller");
    expect(result.current.transcript[1]?.latency?.first_audio_ms).toBe(980);
    expect(result.current.latestLatency?.endpoint_ms).toBe(700);
  });

  it("sends microphone frames, mutes, dtmf and text", async () => {
    const capture = fakeCapture();
    const sockets: FakeSocket[] = [];
    const hook = renderHook(() =>
      useCallSession({
        capture: capture.capture as unknown as (deviceId?: string) => Promise<CaptureHandle>,
        createSocket: (handlers, opts) => {
          const socket = new FakeSocket(handlers, opts);
          sockets.push(socket);
          return socket as unknown as CallSocket;
        },
        createPlayer: () => fakePlayer(),
      }),
    );
    await act(async () => {
      await hook.result.current.start();
    });
    const socket = sockets.at(-1);
    act(() => {
      capture.handle.emitFrame(new Int16Array(320).fill(1000));
    });
    expect(socket?.audio).toHaveLength(1);
    expect(hook.result.current.levelDb).toBeGreaterThan(-60);
    act(() => hook.result.current.toggleMute());
    act(() => {
      capture.handle.emitFrame(new Int16Array(320).fill(1000));
    });
    expect(socket?.audio).toHaveLength(1);
    expect(socket?.muted).toBe(true);
    act(() => hook.result.current.sendDtmf("7"));
    act(() => hook.result.current.sendText("hola"));
    expect(socket?.dtmf).toEqual(["7"]);
    expect(socket?.text).toEqual(["hola"]);
  });

  it("ends the call on hangup without reporting a socket error", async () => {
    const capture = fakeCapture();
    const sockets: FakeSocket[] = [];
    const player = fakePlayer();
    const { result } = renderHook(() =>
      useCallSession({
        capture: capture.capture as unknown as (deviceId?: string) => Promise<CaptureHandle>,
        createSocket: (handlers, opts) => {
          const socket = new FakeSocket(handlers, opts);
          sockets.push(socket);
          return socket as unknown as CallSocket;
        },
        createPlayer: () => player,
      }),
    );
    await act(async () => {
      await result.current.start();
    });
    act(() => result.current.hangup());
    expect(result.current.state).toBe("ended");
    expect(result.current.endedReason).toBe("hangup");
    expect(sockets[0]?.hangupSent).toBe(true);
    expect(capture.handle.stopped).toBe(true);
    expect(player.cleared).toBe(true);
    expect(result.current.error).toBeNull();
  });

  it("reports a denied microphone", async () => {
    const capture = vi.fn(() => Promise.reject(new Error("NotAllowedError")));
    const { result } = setup({ capture });
    await act(async () => {
      await result.current.start();
    });
    expect(result.current.state).toBe("error");
    expect(result.current.error?.code).toBe("mic-denied");
  });

  it("reports a dropped socket", async () => {
    const capture = fakeCapture();
    const sockets: FakeSocket[] = [];
    const { result } = renderHook(() =>
      useCallSession({
        capture: capture.capture as unknown as (deviceId?: string) => Promise<CaptureHandle>,
        createSocket: (handlers, opts) => {
          const socket = new FakeSocket(handlers, opts);
          sockets.push(socket);
          return socket as unknown as CallSocket;
        },
        createPlayer: () => fakePlayer(),
      }),
    );
    await act(async () => {
      await result.current.start();
    });
    act(() => sockets[0]?.emitClose());
    expect(result.current.state).toBe("error");
    expect(result.current.error?.code).toBe("socket-closed");
    expect(capture.handle.stopped).toBe(true);
  });
});
