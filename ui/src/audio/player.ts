/** Agent playback scheduling for the browser simulator (D13). */

export const PLAYBACK_LEAD_S = 0.02;
export const PLAYBACK_SAMPLE_RATE = 16000;

export class PcmPlayer {
  private nextTime = 0;
  private sources: AudioBufferSourceNode[] = [];

  constructor(private readonly context: AudioContext) {}

  get nextStartTime(): number {
    return this.nextTime;
  }

  enqueue(frame: Int16Array): void {
    if (frame.length === 0) return;
    const buffer = this.context.createBuffer(1, frame.length, PLAYBACK_SAMPLE_RATE);
    const channel = buffer.getChannelData(0);
    for (let index = 0; index < frame.length; index += 1) {
      channel[index] = (frame[index] ?? 0) / 32768;
    }
    const source = this.context.createBufferSource();
    source.buffer = buffer;
    source.connect(this.context.destination);
    const when = Math.max(this.context.currentTime + PLAYBACK_LEAD_S, this.nextTime);
    source.start(when);
    this.nextTime = when + frame.length / PLAYBACK_SAMPLE_RATE;
    source.onended = () => {
      this.sources = this.sources.filter((candidate) => candidate !== source);
    };
    this.sources.push(source);
  }

  clear(): void {
    for (const source of this.sources) {
      try {
        source.stop();
      } catch {
        // A source that already ended cannot be stopped again.
      }
    }
    this.sources = [];
    this.nextTime = 0;
  }
}
