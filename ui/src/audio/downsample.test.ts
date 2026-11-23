import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it, vi } from "vitest";
import { createDownsampler, FRAME_SAMPLES } from "./downsample";

function sine(rate: number, frequency: number, seconds: number, amplitude = 0.5): Float32Array {
  const length = Math.round(rate * seconds);
  const samples = new Float32Array(length);
  for (let index = 0; index < length; index += 1) {
    samples[index] = amplitude * Math.sin((2 * Math.PI * frequency * index) / rate);
  }
  return samples;
}

function flatten(frames: Int16Array[]): Float32Array {
  const total = frames.reduce((sum, frame) => sum + frame.length, 0);
  const result = new Float32Array(total);
  let offset = 0;
  for (const frame of frames) {
    for (let index = 0; index < frame.length; index += 1) {
      result[offset + index] = (frame[index] ?? 0) / 32768;
    }
    offset += frame.length;
  }
  return result;
}

function rms(samples: Float32Array, from = 0, to = samples.length): number {
  let sum = 0;
  for (let index = from; index < to; index += 1) {
    const value = samples[index] ?? 0;
    sum += value * value;
  }
  return Math.sqrt(sum / Math.max(1, to - from));
}

function zeroCrossings(samples: Float32Array): number {
  let crossings = 0;
  let previous = samples[0] ?? 0;
  for (let index = 1; index < samples.length; index += 1) {
    const current = samples[index] ?? 0;
    if ((previous < 0 && current >= 0) || (previous >= 0 && current < 0)) crossings += 1;
    previous = current;
  }
  return crossings;
}

describe("createDownsampler", () => {
  it.each([44100, 48000])("keeps a 1 kHz tone amplitude and frequency at %i Hz", (rate) => {
    const downsampler = createDownsampler(rate, 16000);
    const input = sine(rate, 1000, 1);
    const output = flatten(downsampler.push(input));
    expect(output.length).toBeGreaterThan(15000);
    const skip = 800;
    const expectedRms = 0.5 / Math.SQRT2;
    expect(Math.abs(rms(output, skip, output.length - skip) / expectedRms - 1)).toBeLessThan(0.05);
    const window = output.subarray(skip, skip + 8000);
    const frequency = (zeroCrossings(window) * 16000) / (2 * window.length);
    expect(Math.abs(frequency / 1000 - 1)).toBeLessThan(0.01);
  });

  it("always emits 320-sample frames", () => {
    const downsampler = createDownsampler(48000, 16000);
    const input = sine(48000, 440, 1);
    const frames: Int16Array[] = [];
    for (let offset = 0; offset < input.length; offset += 128) {
      const chunk = input.subarray(offset, Math.min(offset + 128, input.length));
      const emitted = downsampler.push(chunk);
      for (const frame of emitted) {
        expect(frame.length).toBe(FRAME_SAMPLES);
        frames.push(frame);
      }
    }
    expect(frames.length).toBeGreaterThan(0);
  });

  it("carries state across chunk boundaries", () => {
    const input = sine(48000, 700, 0.5);
    const single = flatten(createDownsampler(48000, 16000).push(input));
    const chunked = createDownsampler(48000, 16000);
    const frames: Int16Array[] = [];
    for (let offset = 0; offset < input.length; offset += 128) {
      frames.push(...chunked.push(input.subarray(offset, Math.min(offset + 128, input.length))));
    }
    const incremental = flatten(frames);
    expect(incremental.length).toBe(single.length);
    expect(Array.from(incremental)).toEqual(Array.from(single));
  });

  it("passes through at the output rate", () => {
    const input = sine(16000, 250, 0.1);
    const output = flatten(createDownsampler(16000, 16000).push(input));
    expect(output.length).toBe(input.length);
  });

  it("matches the plain JavaScript worklet copy", () => {
    const source = readFileSync(
      resolve(process.cwd(), "public/worklets/capture.worklet.js"),
      "utf8",
    );
    const posted: Int16Array[] = [];
    class StubProcessor {
      port = {
        postMessage: (frame: Int16Array) => {
          posted.push(frame);
        },
      };
    }
    vi.stubGlobal("AudioWorkletProcessor", StubProcessor);
    const register = vi.fn();
    vi.stubGlobal("registerProcessor", register);
    vi.stubGlobal("sampleRate", 48000);
    // eslint-disable-next-line @typescript-eslint/no-implied-eval -- the worklet cannot be imported as a module in jsdom.
    const factory = new Function(
      `${source}\nreturn { createDownsampler, CaptureProcessor };`,
    ) as () => {
      createDownsampler: (inputRate: number, outputRate: number) => {
        push: (samples: Float32Array) => Int16Array[];
      };
      CaptureProcessor: new (options: {
        processorOptions: { inputRate: number; outputRate: number };
      }) => { process: (inputs: Float32Array[][]) => boolean };
    };
    const worklet = factory();
    expect(register).toHaveBeenCalledWith("clinic-capture", expect.any(Function));

    const input = sine(48000, 900, 0.5);
    const processor = new worklet.CaptureProcessor({
      processorOptions: { inputRate: 48000, outputRate: 16000 },
    });
    for (let offset = 0; offset < input.length; offset += 128) {
      processor.process([[input.subarray(offset, Math.min(offset + 128, input.length))]]);
    }
    const fromWorklet = flatten(posted);

    const reference = createDownsampler(48000, 16000);
    const fromTs: Int16Array[] = [];
    for (let offset = 0; offset < input.length; offset += 128) {
      fromTs.push(...reference.push(input.subarray(offset, Math.min(offset + 128, input.length))));
    }
    const fromTypeScript = flatten(fromTs);
    expect(fromWorklet.length).toBe(fromTypeScript.length);
    expect(Array.from(fromWorklet)).toEqual(Array.from(fromTypeScript));
  });
});
