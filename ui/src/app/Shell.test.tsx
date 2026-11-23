import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { jsonResponse, mockFetch, renderWithProviders, SESSION } from "../test-utils";
import { Shell } from "./Shell";

function ready() {
  return {
    ready: true,
    db: true,
    llm: { ok: true, detail: "qwen2.5:7b-instruct" },
    stt: { ok: true, detail: "small" },
    tts: { ok: true, detail: "davefx" },
    vad: { ok: true, detail: "silero" },
    sip: { ok: false, detail: "disabled" },
  };
}

describe("Shell", () => {
  it("renders the top bar, model pills and demo badge", async () => {
    mockFetch([
      { match: (url: string) => url.endsWith("/auth/me"), response: () => jsonResponse(SESSION) },
      { match: (url: string) => url.endsWith("/ready"), response: () => jsonResponse(ready()) },
      {
        match: (url: string) => url.endsWith("/settings"),
        response: () =>
          jsonResponse({ values: { synthetic_data: true, llm_model: "qwen2.5:7b-instruct" }, secrets: {}, stt_models: [], voices: [], devices: {} }),
      },
      { match: (url: string) => url.endsWith("/auth/logout"), response: () => new Response(null, { status: 204 }) },
    ]);
    renderWithProviders(<Shell />);
    expect(await screen.findByText("Ollama · qwen2.5:7b-instruct")).toBeInTheDocument();
    expect(screen.getByText("STT · small")).toBeInTheDocument();
    expect(screen.getByText("Voz · davefx")).toBeInTheDocument();
    expect(screen.getByText("Demo")).toBeInTheDocument();
  });

  it("toggles the theme from the top bar", async () => {
    const user = userEvent.setup();
    mockFetch([
      { match: (url: string) => url.endsWith("/auth/me"), response: () => jsonResponse(SESSION) },
      { match: (url: string) => url.endsWith("/ready"), response: () => jsonResponse(ready()) },
      {
        match: (url: string) => url.endsWith("/settings"),
        response: () => jsonResponse({ values: { synthetic_data: true }, secrets: {}, stt_models: [], voices: [], devices: {} }),
      },
    ]);
    renderWithProviders(<Shell />);
    await user.click(await screen.findByRole("button", { name: "Cambiar tema" }));
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    expect(window.localStorage.getItem("clinic-theme")).toBe("dark");
  });
});
