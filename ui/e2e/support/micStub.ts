/** Replace `getUserMedia` with the committed Piper caller clip (no hardware needed). */
import type { Page } from "@playwright/test";

export async function installMicStub(page: Page): Promise<void> {
  await page.addInitScript(() => {
    const media = navigator.mediaDevices;
    if (!media) return;
    media.getUserMedia = async (): Promise<MediaStream> => {
      const context = new AudioContext();
      const response = await fetch("/e2e-fixtures/hola_ceibo.wav");
      const bytes = await response.arrayBuffer();
      const buffer = await context.decodeAudioData(bytes);
      const source = context.createBufferSource();
      source.buffer = buffer;
      const destination = context.createMediaStreamDestination();
      source.connect(destination);
      source.start();
      // Keep the graph alive for the duration of the call.
      (window as unknown as { __clinicE2eAudio?: AudioContext }).__clinicE2eAudio =
        context;
      return destination.stream;
    };
  });
}

export async function routeAudioFixture(page: Page, fixture: string): Promise<void> {
  await page.route("**/e2e-fixtures/hola_ceibo.wav", async (route) => {
    await route.fulfill({ path: fixture, contentType: "audio/wav" });
  });
}
