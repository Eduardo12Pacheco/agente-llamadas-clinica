import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { jsonResponse, mockFetch, renderWithProviders, SESSION } from "../test-utils";
import { CommandPalette } from "./CommandPalette";

function ready() {
  return {
    ready: true,
    db: true,
    llm: { ok: true, detail: "qwen2.5:7b-instruct" },
    stt: { ok: true, detail: "fake" },
    tts: { ok: true, detail: "fake" },
    vad: { ok: true, detail: "silero" },
    sip: { ok: false, detail: "disabled" },
  };
}

describe("CommandPalette", () => {
  it("lists routes, filters and closes after choosing one", async () => {
    const user = userEvent.setup();
    mockFetch([
      { match: (url: string) => url.endsWith("/auth/me"), response: () => jsonResponse(SESSION) },
      { match: (url: string) => url.endsWith("/ready"), response: () => jsonResponse(ready()) },
      { match: (url: string) => url.endsWith("/auth/logout"), response: () => new Response(null, { status: 204 }) },
    ]);
    const onOpenChange = vi.fn();
    renderWithProviders(<CommandPalette open onOpenChange={onOpenChange} />);
    expect(await screen.findByLabelText("Buscar una pantalla o acción…")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Buscar una pantalla o acción…"), "agenda");
    await user.click(await screen.findByText("Agenda"));
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});
