/** Microphone capture through the D13 AudioWorklet. */

export const CAPTURE_WORKLET_URL = "/worklets/capture.worklet.js";
export const CAPTURE_PROCESSOR = "clinic-capture";

export interface CaptureHandle {
  stream: MediaStream;
  node: AudioWorkletNode;
  stop: () => void;
  onFrame: (listener: (frame: Int16Array) => void) => () => void;
}

const listeners = new WeakMap<CaptureHandle, Set<(frame: Int16Array) => void>>();

export async function startCapture(deviceId?: string): Promise<CaptureHandle> {
  const constraints: MediaStreamConstraints = {
    audio: {
      ...(deviceId ? { deviceId: { exact: deviceId } } : {}),
      channelCount: 1,
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    },
  };
  const stream = await navigator.mediaDevices.getUserMedia(constraints);
  const context = new AudioContext();
  try {
    await context.audioWorklet.addModule(CAPTURE_WORKLET_URL);
    const source = context.createMediaStreamSource(stream);
    const node = new AudioWorkletNode(context, CAPTURE_PROCESSOR, {
      processorOptions: { inputRate: context.sampleRate, outputRate: 16000 },
    });
    source.connect(node);
    // Connect the silent worklet output so the graph keeps pulling frames.
    node.connect(context.destination);
    const handle: CaptureHandle = {
      stream,
      node,
      stop: () => {
        for (const track of stream.getTracks()) track.stop();
        source.disconnect();
        node.disconnect();
        void context.close().catch(() => undefined);
      },
      onFrame: (listener) => {
        const set = listeners.get(handle) ?? new Set();
        set.add(listener);
        listeners.set(handle, set);
        return () => {
          set.delete(listener);
        };
      },
    };
    node.port.onmessage = (message: MessageEvent<unknown>) => {
      if (!(message.data instanceof Int16Array)) return;
      for (const listener of listeners.get(handle) ?? []) listener(message.data);
    };
    return handle;
  } catch (error) {
    for (const track of stream.getTracks()) track.stop();
    void context.close().catch(() => undefined);
    throw error;
  }
}
