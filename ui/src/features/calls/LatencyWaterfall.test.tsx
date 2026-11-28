import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CallTurn } from "../../lib/api";
import { LatencyWaterfall, latencySegments } from "./LatencyWaterfall";

function turn(overrides: Partial<CallTurn> = {}): CallTurn {
  return {
    idx: 1,
    role: "agent",
    source: "speech",
    text: "Buenos días",
    interrupted: false,
    confidence: null,
    started_ms: 1200,
    ended_ms: 3600,
    endpoint_ms: 700,
    stt_ms: 400,
    llm_first_token_ms: 200,
    llm_total_ms: 650,
    tts_first_chunk_ms: 180,
    first_audio_ms: 980,
    decisions: [],
    trace_id: null,
    trace_turn: null,
    ...overrides,
  };
}

describe("latencySegments", () => {
  it("keeps only present stages and sums them", () => {
    const segments = latencySegments(turn());
    expect(segments.map((segment) => segment.key)).toEqual(["endpoint", "stt", "llm", "tts"]);
    expect(segments.reduce((total, segment) => total + segment.ms, 0)).toBe(1930);
  });

  it("drops missing stages", () => {
    expect(latencySegments(turn({ stt_ms: null, tts_first_chunk_ms: null })).map((s) => s.key)).toEqual([
      "endpoint",
      "llm",
    ]);
    expect(latencySegments(turn({ endpoint_ms: null, stt_ms: null, llm_total_ms: null, tts_first_chunk_ms: null }))).toEqual([]);
  });
});

describe("LatencyWaterfall", () => {
  it("renders the headline and the timestamp on one meta line", () => {
    render(<LatencyWaterfall turn={turn()} timestamp="09:02" />);
    const meta = screen.getByTestId("latency-meta");
    expect(meta).toHaveTextContent("09:02");
    expect(meta).toHaveTextContent("1.er audio 980 ms");
    expect(screen.getByRole("img", { name: /Endpoint 700 ms/ })).toBeInTheDocument();
  });

  it("gives every segment its value on hover", () => {
    render(<LatencyWaterfall turn={turn()} timestamp="09:02" />);
    expect(screen.getByTitle("Endpoint: 700 ms")).toBeInTheDocument();
    expect(screen.getByTitle("STT: 400 ms")).toBeInTheDocument();
    expect(screen.getByTitle("LLM: 650 ms")).toBeInTheDocument();
    expect(screen.getByTitle("TTS: 180 ms")).toBeInTheDocument();
  });

  it("renders nothing when the turn has no latency", () => {
    render(
      <LatencyWaterfall
        turn={turn({ endpoint_ms: null, stt_ms: null, llm_total_ms: null, tts_first_chunk_ms: null, first_audio_ms: null })}
        timestamp="09:02"
      />,
    );
    expect(screen.queryByTestId("latency-meta")).not.toBeInTheDocument();
  });
});
