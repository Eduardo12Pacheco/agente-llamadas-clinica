import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { TraceTimeline } from "./TraceTimeline";

describe("TraceTimeline", () => {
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
