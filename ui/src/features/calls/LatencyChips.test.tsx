import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CallTurn } from "../../lib/api";
import { LatencyChips } from "./LatencyChips";

function turn(overrides: Partial<CallTurn> = {}): CallTurn {
  return {
    idx: 1,
    role: "agent",
    source: "speech",
    text: "Buenos días",
    interrupted: false,
    confidence: null,
    endpoint_ms: 700,
    stt_ms: 412,
    llm_first_token_ms: 200,
    llm_total_ms: 1200,
    tts_first_chunk_ms: 180,
    first_audio_ms: 980,
    ...overrides,
  };
}

describe("LatencyChips", () => {
  it("prints one unit per latency value", () => {
    render(<LatencyChips turn={turn()} />);
    expect(screen.getByText("STT 412 ms")).toBeInTheDocument();
    expect(screen.getByText("LLM 1,2 s")).toBeInTheDocument();
    expect(screen.getByText("TTS 180 ms")).toBeInTheDocument();
    expect(screen.getByText("1.er audio 980 ms")).toBeInTheDocument();
    expect(screen.queryByText(/ms ms/)).not.toBeInTheDocument();
  });

  it("skips missing values", () => {
    render(
      <LatencyChips
        turn={turn({ stt_ms: null, llm_total_ms: null, tts_first_chunk_ms: null, first_audio_ms: null })}
      />,
    );
    expect(screen.queryByLabelText("Latencia")).not.toBeInTheDocument();
  });
});
