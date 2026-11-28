import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "../../test-utils";
import { CallStage, type CallStageProps } from "./CallStage";

function props(overrides: Partial<CallStageProps> = {}): CallStageProps {
  return {
    state: "idle",
    startedAt: null,
    active: false,
    transcript: [],
    latestLatency: null,
    degraded: [],
    error: null,
    muted: false,
    levelDb: -60,
    devices: [],
    inputDevice: "",
    scenarioLabel: null,
    onStart: vi.fn(),
    onHangup: vi.fn(),
    onToggleMute: vi.fn(),
    onDigit: vi.fn(),
    onSendText: vi.fn(),
    onDeviceChange: vi.fn(),
    ...overrides,
  };
}

describe("CallStage", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it.each([
    ["idle", "Listo para llamar"],
    ["connecting", "Conectando…"],
    ["listening", "Escuchando"],
    ["thinking", "Pensando"],
    ["speaking", "Hablando"],
    ["ended", "Llamada finalizada"],
  ] as const)("renders the %s state", (state, label) => {
    renderWithProviders(<CallStage {...props({ state })} />, { route: "/simulador" });
    expect(screen.getByText(label)).toBeInTheDocument();
  });

  it("starts a call from the idle ring button", async () => {
    const onStart = vi.fn();
    renderWithProviders(<CallStage {...props({ onStart })} />, { route: "/simulador" });
    await userEvent.click(screen.getByRole("button", { name: "Iniciar llamada" }));
    expect(onStart).toHaveBeenCalledTimes(1);
  });

  it("shows mute and hang-up only while the call is active", async () => {
    const onHangup = vi.fn();
    const onToggleMute = vi.fn();
    renderWithProviders(
      <CallStage {...props({ state: "listening", active: true, onHangup, onToggleMute })} />,
      { route: "/simulador" },
    );
    expect(screen.queryByRole("button", { name: "Iniciar llamada" })).not.toBeInTheDocument();
    const hangupButtons = screen.getAllByRole("button", { name: "Colgar" });
    expect(hangupButtons.length).toBeGreaterThan(0);
    await userEvent.click(screen.getByRole("button", { name: "Silenciar micrófono" }));
    expect(onToggleMute).toHaveBeenCalled();
    await userEvent.click(hangupButtons[0] as HTMLElement);
    expect(onHangup).toHaveBeenCalled();
  });

  it("renders the microphone-denied banner with a retry action", () => {
    renderWithProviders(
      <CallStage
        {...props({ state: "error", error: { code: "mic-denied" } })}
      />,
      { route: "/simulador" },
    );
    expect(screen.getByText("No se pudo acceder al micrófono.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Reintentar micrófono/ })).toBeInTheDocument();
  });

  it("renders degraded components and transcript bubbles", () => {
    renderWithProviders(
      <CallStage
        {...props({
          state: "thinking",
          active: true,
          degraded: ["tts"],
          transcript: [
            { id: 1, role: "caller", text: "Hola", turn: 1, latency: null },
            {
              id: 2,
              role: "agent",
              text: "Buenos días",
              turn: 1,
              latency: {
                turn: 1,
                endpoint_ms: 700,
                stt_ms: 400,
                llm_first_token_ms: 100,
                llm_total_ms: 600,
                tts_first_chunk_ms: 180,
                first_audio_ms: 980,
              },
            },
          ],
        })}
      />,
      { route: "/simulador" },
    );
    expect(screen.getByText(/Componentes degradados: tts/)).toBeInTheDocument();
    expect(screen.getByText("Hola")).toBeInTheDocument();
    expect(screen.getByText("Buenos días")).toBeInTheDocument();
    expect(screen.getByText("1.er audio 980 ms")).toBeInTheDocument();
  });

  it("sends the text fallback when the caller writes", async () => {
    const onSendText = vi.fn();
    renderWithProviders(
      <CallStage {...props({ state: "listening", active: true, onSendText })} />,
      { route: "/simulador" },
    );
    const input = screen.getByPlaceholderText("Escribir en vez de hablar");
    await userEvent.type(input, "Quiero una cita{Enter}");
    expect(onSendText).toHaveBeenCalledWith("Quiero una cita");
  });

  it("drives the ring and the header from the same state and ticks the timer", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-01T10:00:10Z"));
    renderWithProviders(
      <CallStage
        {...props({
          state: "speaking",
          active: true,
          startedAt: "2026-12-01T10:00:00Z",
        })}
      />,
      { route: "/simulador" },
    );
    expect(screen.getByText("Hablando")).toBeInTheDocument();
    expect(screen.getByText("10 s")).toBeInTheDocument();
    expect(document.querySelector('[data-state="speaking"]')).not.toBeNull();
    act(() => {
      vi.advanceTimersByTime(5_000);
    });
    expect(screen.getByText("15 s")).toBeInTheDocument();
  });

  it("formats every latency chip with a single unit", () => {
    renderWithProviders(
      <CallStage
        {...props({
          state: "speaking",
          active: true,
          latestLatency: {
            turn: 1,
            endpoint_ms: 700,
            stt_ms: 412,
            llm_first_token_ms: 200,
            llm_total_ms: 1250,
            tts_first_chunk_ms: 180,
            first_audio_ms: 980,
          },
        })}
      />,
      { route: "/simulador" },
    );
    expect(screen.getByText("Endpoint 700 ms")).toBeInTheDocument();
    expect(screen.getByText("STT 412 ms")).toBeInTheDocument();
    expect(screen.getByText("LLM 1,3 s")).toBeInTheDocument();
    expect(screen.getByText("1.er audio 980 ms")).toBeInTheDocument();
    expect(screen.queryByText(/ms ms/)).not.toBeInTheDocument();
  });

  it("shows an em dash, never 0 ms, for stages a text turn did not run", () => {
    renderWithProviders(
      <CallStage
        {...props({
          state: "speaking",
          active: true,
          latestLatency: {
            turn: 1,
            endpoint_ms: 0,
            stt_ms: 0,
            llm_first_token_ms: 200,
            llm_total_ms: 1250,
            tts_first_chunk_ms: 180,
            first_audio_ms: 980,
          },
        })}
      />,
      { route: "/simulador" },
    );
    expect(screen.getByText("Endpoint —")).toBeInTheDocument();
    expect(screen.getByText("STT —")).toBeInTheDocument();
    expect(screen.queryByText("Endpoint 0 ms")).not.toBeInTheDocument();
    expect(screen.queryByText("STT 0 ms")).not.toBeInTheDocument();
  });
});
