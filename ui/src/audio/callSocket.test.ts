import { beforeEach, describe, expect, it, vi } from "vitest";
import { CallSocket, CALL_FRAME_BYTES, parseServerEvent } from "./callSocket";

class MockWebSocket {
  static instances: MockWebSocket[] = [];
  readonly url: string;
  readyState = 0;
  binaryType = "blob";
  sent: Array<string | ArrayBuffer | Blob> = [];
  onopen: (() => void) | null = null;
  onmessage: ((message: { data: unknown }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;

  constructor(url: string) {
    this.url = url;
    MockWebSocket.instances.push(this);
  }

  send(data: string | ArrayBuffer | Blob): void {
    this.sent.push(data);
  }

  open(): void {
    this.readyState = 1;
    this.onopen?.();
  }

  receive(data: unknown): void {
    this.onmessage?.({ data });
  }

  close(): void {
    this.readyState = 3;
    this.onclose?.();
  }
}

function jsonSent(item: unknown): unknown {
  if (typeof item !== "string") throw new Error("expected a JSON text frame");
  return JSON.parse(item) as unknown;
}

function handlers() {
  return {
    onEvent: vi.fn(),
    onAudio: vi.fn(),
    onClose: vi.fn(),
  };
}

describe("CallSocket", () => {
  beforeEach(() => {
    MockWebSocket.instances = [];
    vi.stubGlobal("WebSocket", MockWebSocket);
  });

  it("sends the start frame first when the socket opens", () => {
    const callback = handlers();
    const socket = new CallSocket(callback, { scenario: "demo", inputLabel: "browser" });
    const ws = MockWebSocket.instances[0];
    expect(ws).toBeDefined();
    expect(ws?.sent).toHaveLength(0);
    ws?.open();
    expect(ws?.sent).toHaveLength(1);
    expect(jsonSent(ws?.sent[0])).toEqual({
      type: "start",
      scenario: "demo",
      input_label: "browser",
    });
    socket.close();
  });

  it("sends exactly 640-byte PCM frames", () => {
    const callback = handlers();
    const socket = new CallSocket(callback);
    const ws = MockWebSocket.instances[0];
    ws?.open();
    socket.sendAudio(new Int16Array(320).fill(1));
    const binary = ws?.sent[1];
    expect(binary).toBeInstanceOf(ArrayBuffer);
    expect((binary as ArrayBuffer).byteLength).toBe(CALL_FRAME_BYTES);
  });

  it("decodes server binary audio and ignores wrong frame sizes", () => {
    const callback = handlers();
    new CallSocket(callback);
    const ws = MockWebSocket.instances[0];
    ws?.open();
    ws?.receive(new Int16Array(320).fill(2).buffer);
    expect(callback.onAudio).toHaveBeenCalledTimes(1);
    expect((callback.onAudio.mock.calls[0]?.[0] as Int16Array).length).toBe(320);
    ws?.receive(new Int16Array(160).buffer);
    expect(callback.onAudio).toHaveBeenCalledTimes(1);
  });

  it("decodes typed server events and drops unknown frames", () => {
    const callback = handlers();
    new CallSocket(callback);
    const ws = MockWebSocket.instances[0];
    ws?.open();
    ws?.receive(
      JSON.stringify({
        type: "transcript",
        role: "agent",
        text: "Hola",
        final: true,
        turn: 2,
      }),
    );
    expect(callback.onEvent).toHaveBeenCalledWith({
      type: "transcript",
      role: "agent",
      text: "Hola",
      final: true,
      turn: 2,
    });
    ws?.receive(JSON.stringify({ type: "unknown" }));
    ws?.receive("not json");
    expect(callback.onEvent).toHaveBeenCalledTimes(1);
  });

  it("sends control messages and reports a dropped connection", () => {
    const callback = handlers();
    const socket = new CallSocket(callback);
    const ws = MockWebSocket.instances[0];
    ws?.open();
    socket.sendDtmf("5");
    socket.setMuted(true);
    socket.sendText("hola");
    socket.hangup();
    expect(ws?.sent.slice(1).map(jsonSent)).toEqual([
      { type: "dtmf", digit: "5" },
      { type: "mute", muted: true },
      { type: "text", text: "hola" },
      { type: "hangup" },
    ]);
    socket.close();
    expect(callback.onClose).toHaveBeenCalledWith("socket-closed");
  });
});

describe("parseServerEvent", () => {
  it("returns null for malformed payloads", () => {
    expect(parseServerEvent("{")).toBeNull();
    expect(parseServerEvent(JSON.stringify({ type: 3 }))).toBeNull();
  });
});
