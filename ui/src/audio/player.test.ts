import { describe, expect, it } from "vitest";
import { PcmPlayer } from "./player";

class FakeSource {
  buffer: AudioBuffer | null = null;
  connected = false;
  starts: number[] = [];
  stopped = false;
  onended: (() => void) | null = null;

  connect(): void {
    this.connected = true;
  }

  start(when: number): void {
    this.starts.push(when);
  }

  stop(): void {
    this.stopped = true;
  }
}

class FakeContext {
  currentTime = 10;
  destination = {};
  sources: FakeSource[] = [];
  channels: Float32Array[] = [];

  createBuffer(_channels: number, length: number): AudioBuffer {
    const data = new Float32Array(length);
    this.channels.push(data);
    return {
      getChannelData: () => data,
    } as unknown as AudioBuffer;
  }

  createBufferSource(): AudioBufferSourceNode {
    const source = new FakeSource();
    this.sources.push(source);
    return source as unknown as AudioBufferSourceNode;
  }
}

function frame(value = 16384): Int16Array {
  return new Int16Array(320).fill(value);
}

describe("PcmPlayer", () => {
  it("schedules chunks with a 20 ms lead and keeps a contiguous timeline", () => {
    const context = new FakeContext();
    const player = new PcmPlayer(context as unknown as AudioContext);
    player.enqueue(frame());
    player.enqueue(frame());
    expect(context.sources.map((source) => source.starts[0])).toEqual([10.02, 10.04]);
    expect(player.nextStartTime).toBeCloseTo(10.06, 5);
  });

  it("schedules from currentTime when the queue has drained", () => {
    const context = new FakeContext();
    const player = new PcmPlayer(context as unknown as AudioContext);
    player.enqueue(frame());
    context.currentTime = 20;
    player.enqueue(frame());
    expect(context.sources[1]?.starts[0]).toBeCloseTo(20.02, 5);
  });

  it("converts PCM16 to float samples", () => {
    const context = new FakeContext();
    const player = new PcmPlayer(context as unknown as AudioContext);
    player.enqueue(new Int16Array(320).fill(32768 / 2));
    expect(context.channels[0]?.[0]).toBeCloseTo(0.5, 5);
  });

  it("clear stops every source and resets the timeline", () => {
    const context = new FakeContext();
    const player = new PcmPlayer(context as unknown as AudioContext);
    player.enqueue(frame());
    player.enqueue(frame());
    player.clear();
    expect(context.sources.every((source) => source.stopped)).toBe(true);
    expect(player.nextStartTime).toBe(0);
    player.enqueue(frame());
    expect(context.sources[2]?.starts[0]).toBeCloseTo(10.02, 5);
  });
});
