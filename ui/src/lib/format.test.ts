import { describe, expect, it } from "vitest";
import { formatDuration, formatMs, initials, shortId } from "./format";

describe("format", () => {
  it("formats durations and milliseconds with an em dash for missing data", () => {
    expect(formatDuration(95_000)).toBe("01:35");
    expect(formatDuration(null)).toBe("—");
    expect(formatMs(412)).toBe("412 ms");
    expect(formatMs(null)).toBe("—");
  });

  it("builds initials and short ids", () => {
    expect(initials("Ana María Torres")).toBe("AM");
    expect(initials(null)).toBe("");
    expect(shortId("CALL-123456789")).toBe("CALL-123");
  });
});
