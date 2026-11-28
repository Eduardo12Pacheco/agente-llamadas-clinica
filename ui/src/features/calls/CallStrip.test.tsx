import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { CallDetail } from "../../lib/api";
import { CallStrip, waveformBars } from "./CallStrip";

function detail(overrides: Partial<CallDetail> = {}): CallDetail {
  return {
    id: "CALL-1",
    channel: "browser",
    status: "ended",
    owner: "bot",
    started_at: "2026-12-01T14:00:00Z",
    ended_at: "2026-12-01T14:02:00Z",
    end_reason: "hangup",
    caller_label: "browser",
    caller_hint: null,
    patient_id: "P0001",
    patient_name: "Ana Torres",
    verified: true,
    risk_score: 0,
    summary: null,
    duration_ms: 120_000,
    state: "ended",
    recording_available: false,
    identity: {
      status: "verified",
      attempts_left: 3,
      cedula_requested: true,
      cedula_collected: true,
      cedula_match: true,
      blocked_tools: [],
    },
    turns: [
      {
        idx: 0,
        role: "caller",
        source: "speech",
        text: "Hola, quiero una limpieza",
        interrupted: false,
        confidence: null,
        started_ms: 0,
        ended_ms: 1200,
        endpoint_ms: null,
        stt_ms: null,
        llm_first_token_ms: null,
        llm_total_ms: null,
        tts_first_chunk_ms: null,
        first_audio_ms: null,
        decisions: [],
    trace_id: null,
    trace_turn: null,
      },
      {
        idx: 1,
        role: "agent",
        source: "text",
        text: "Con gusto, ¿cuál es su cédula?",
        interrupted: false,
        confidence: null,
        started_ms: 1200,
        ended_ms: 3600,
        endpoint_ms: 640,
        stt_ms: 410,
        llm_first_token_ms: 220,
        llm_total_ms: 780,
        tts_first_chunk_ms: 190,
        first_audio_ms: 1180,
        decisions: [],
    trace_id: null,
    trace_turn: null,
      },
    ],
    ticket: null,
    events: [],
    ...overrides,
  };
}

describe("CallStrip", () => {
  it("shows the turn-state pill and timer for a live call", () => {
    render(
      <CallStrip
        call={detail({ status: "active", state: "speaking" })}
        elapsedMs={65_000}
      />,
    );
    expect(screen.getByText("Hablando")).toBeInTheDocument();
    expect(screen.getByText("1 min 05 s")).toBeInTheDocument();
    expect(screen.getByTestId("call-strip")).toHaveAttribute("data-state", "speaking");
  });

  it("shows one muted and one accent waveform row with an honest tooltip", () => {
    render(<CallStrip call={detail()} elapsedMs={120_000} />);
    expect(screen.getByLabelText("Nivel del paciente")).toBeInTheDocument();
    expect(screen.getByLabelText("Nivel del agente")).toBeInTheDocument();
    expect(screen.getByTitle(/envolvente determinista/i)).toBeInTheDocument();
  });

  it("offers recording playback only when audio is stored", async () => {
    const onPlay = vi.fn();
    const { rerender } = render(<CallStrip call={detail()} elapsedMs={120_000} />);
    expect(screen.queryByRole("button", { name: "Reproducir la grabación" })).not.toBeInTheDocument();

    rerender(
      <CallStrip
        call={detail({ recording_available: true })}
        elapsedMs={120_000}
        onPlayRecording={onPlay}
        playing={false}
      />,
    );
    const button = screen.getByRole("button", { name: "Reproducir la grabación" });
    await userEvent.click(button);
    expect(onPlay).toHaveBeenCalledTimes(1);
  });

  it("uses the design-system duration for ended calls", () => {
    render(<CallStrip call={detail({ duration_ms: 134_000 })} elapsedMs={134_000} />);
    expect(screen.getByText("Finalizada")).toBeInTheDocument();
    expect(screen.getByText("2 min 14 s")).toBeInTheDocument();
  });
});

describe("waveformBars", () => {
  it("is deterministic and bounded", () => {
    const turns = detail().turns;
    const first = waveformBars(turns, "agent");
    const second = waveformBars(turns, "agent");
    expect(first).toEqual(second);
    expect(first.length).toBeGreaterThan(0);
    for (const value of first) {
      expect(value).toBeGreaterThan(0);
      expect(value).toBeLessThanOrEqual(1);
    }
  });

  it("returns an empty envelope for the missing speaker", () => {
    expect(waveformBars([], "caller")).toEqual([]);
  });
});
