/**
 * Browser microphone downsampler (D13).
 *
 * The same algorithm lives in `public/worklets/capture.worklet.js` because an
 * AudioWorklet module cannot import TypeScript. Keep both copies in sync; a
 * test loads the worklet source and asserts byte-identical frames.
 */

export const OUTPUT_RATE = 16000;
export const FRAME_SAMPLES = 320;
const INT16_MAX = 32767;
const INT16_MIN = -32768;

function toPcm16(sample: number): number {
  const scaled = Math.round(sample * 32768);
  if (scaled > INT16_MAX) return INT16_MAX;
  if (scaled < INT16_MIN) return INT16_MIN;
  return scaled;
}

export interface Downsampler {
  push(samples: Float32Array): Int16Array[];
}

/**
 * Move the input stream to 16 kHz with a moving average low-pass of
 * `ceil(ratio)` samples followed by linear interpolation at `k * ratio`.
 * Frames are always `FRAME_SAMPLES` long and state is carried across pushes.
 */
export function createDownsampler(inputRate: number, outputRate = OUTPUT_RATE): Downsampler {
  if (!(inputRate > 0) || !(outputRate > 0)) {
    throw new Error("sample rates must be positive");
  }
  const ratio = inputRate / outputRate;
  const windowSize = Math.ceil(ratio);
  const passthrough = Math.abs(ratio - 1) < 1e-9;

  let samples: number[] = [];
  let samplesStart = 0;
  let filtered: number[] = [];
  let filteredStart = 0;
  let nextOutput = 0;
  let frame: number[] = [];

  const flush = (frames: Int16Array[]): void => {
    while (frame.length >= FRAME_SAMPLES) {
      const out = new Int16Array(FRAME_SAMPLES);
      for (let index = 0; index < FRAME_SAMPLES; index += 1) {
        out[index] = frame[index] ?? 0;
      }
      frame = frame.slice(FRAME_SAMPLES);
      frames.push(out);
    }
  };

  return {
    push(input: Float32Array): Int16Array[] {
      const frames: Int16Array[] = [];
      if (passthrough) {
        for (let index = 0; index < input.length; index += 1) {
          frame.push(toPcm16(input[index] ?? 0));
          flush(frames);
        }
        return frames;
      }

      const firstNewFiltered = filteredStart + filtered.length;
      const neededRawStart = Math.max(0, firstNewFiltered - windowSize + 1);
      if (samplesStart < neededRawStart) {
        samples = samples.slice(neededRawStart - samplesStart);
        samplesStart = neededRawStart;
      }
      for (let index = 0; index < input.length; index += 1) {
        samples.push(input[index] ?? 0);
      }
      const samplesEnd = samplesStart + samples.length;
      for (let index = firstNewFiltered; index < samplesEnd; index += 1) {
        const from = Math.max(samplesStart, index - windowSize + 1);
        let sum = 0;
        for (let cursor = from; cursor <= index; cursor += 1) {
          sum += samples[cursor - samplesStart] ?? 0;
        }
        filtered.push(sum / (index - from + 1));
      }

      const filteredEnd = filteredStart + filtered.length;
      for (;;) {
        const position = nextOutput * ratio;
        const base = Math.floor(position);
        if (base + 1 >= filteredEnd) break;
        const left = filtered[base - filteredStart] ?? 0;
        const right = filtered[base + 1 - filteredStart] ?? 0;
        const fraction = position - base;
        frame.push(toPcm16(left + fraction * (right - left)));
        nextOutput += 1;
        flush(frames);
      }

      const keepFrom = Math.min(Math.floor(nextOutput * ratio), filteredEnd);
      if (keepFrom > filteredStart) {
        filtered = filtered.slice(keepFrom - filteredStart);
        filteredStart = keepFrom;
      }
      const nextFiltered = filteredStart + filtered.length;
      const keepRaw = Math.max(0, nextFiltered - windowSize + 1);
      if (keepRaw > samplesStart) {
        samples = samples.slice(keepRaw - samplesStart);
        samplesStart = keepRaw;
      }
      return frames;
    },
  };
}
