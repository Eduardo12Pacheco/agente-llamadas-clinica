import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { TraceTimeline } from "./TraceTimeline";

describe("TraceTimeline", () => {
  it("does not draw a bar for a zero-duration span and never prints a fake 0 ms", () => {
    render(
      <TraceTimeline
        spans={[
          { name: "Ingesta", duration_ms: 0 },
          { name: "Agente", duration_ms: 0.4 },
        ]}
      />,
    );
    expect(screen.getByText("0 ms")).toBeInTheDocument();
    expect(screen.getByText("<1 ms")).toBeInTheDocument();
    expect(screen.getAllByTestId("span-bar")).toHaveLength(1);
  });

  it("renders spans with relative bars and expandable JSON", () => {
    render(
      <TraceTimeline
        spans={[
          { name: "STT", duration_ms: 400, detail: { backend: "fake" } },
          { name: "LLM", duration_ms: 800, status: "error" },
        ]}
      />,
    );
    expect(screen.getByText("STT")).toBeInTheDocument();
    expect(screen.getByText("800 ms")).toBeInTheDocument();
    expect(screen.getByText("JSON")).toBeInTheDocument();
    expect(screen.getByText(/"backend"/)).toBeInTheDocument();
  });
});
