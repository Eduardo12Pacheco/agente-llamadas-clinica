import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CallRing } from "./CallRing";

describe("CallRing", () => {
  it("animates the ring only when reduced motion is off", () => {
    vi.spyOn(window, "matchMedia").mockImplementation(
      (query: string) =>
        ({
          matches: false,
          media: query,
          onchange: null,
          addListener: vi.fn(),
          removeListener: vi.fn(),
          addEventListener: vi.fn(),
          removeEventListener: vi.fn(),
          dispatchEvent: vi.fn(),
        }),
    );
    render(
      <CallRing state="listening" active levelDb={-20} onStart={vi.fn()} onHangup={vi.fn()} />,
    );
    const ring = screen.getByRole("button", { name: "Colgar" }).closest("[data-reduced-motion]");
    expect(ring).toHaveAttribute("data-reduced-motion", "false");
  });

  it("disables animation and still exposes a text label under reduced motion", () => {
    vi.spyOn(window, "matchMedia").mockImplementation(
      (query: string) =>
        ({
          matches: true,
          media: query,
          onchange: null,
          addListener: vi.fn(),
          removeListener: vi.fn(),
          addEventListener: vi.fn(),
          removeEventListener: vi.fn(),
          dispatchEvent: vi.fn(),
        }),
    );
    render(
      <CallRing state="speaking" active levelDb={-10} onStart={vi.fn()} onHangup={vi.fn()} />,
    );
    const container = screen.getByRole("button", { name: "Colgar" }).closest("[data-reduced-motion]");
    expect(container).toHaveAttribute("data-reduced-motion", "true");
    expect(container).toHaveAttribute("data-state", "speaking");
    expect(screen.getByRole("button", { name: "Colgar" })).toBeInTheDocument();
  });
});
