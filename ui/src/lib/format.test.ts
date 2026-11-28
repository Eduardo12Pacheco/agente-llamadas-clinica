import { describe, expect, it } from "vitest";
import {
  formatCountdown,
  formatDuration,
  formatElapsed,
  formatMs,
  initials,
  shortId,
} from "./format";

describe("format", () => {
  it("formats durations with the design-system units", () => {
    expect(formatDuration(0)).toBe("<1 s");
    expect(formatDuration(999)).toBe("<1 s");
    expect(formatDuration(12_000)).toBe("12 s");
    expect(formatDuration(65_000)).toBe("1 min 05 s");
    expect(formatDuration(245_000)).toBe("4 min 05 s");
    expect(formatDuration(8_100_000)).toBe("2 h 15 min");
    expect(formatDuration(null)).toBe("—");
    expect(formatDuration(Number.NaN)).toBe("—");
  });

  it("keeps a single unit for latencies and never prints milliseconds twice", () => {
    expect(formatMs(412)).toBe("412 ms");
    expect(formatMs(999)).toBe("999 ms");
    expect(formatMs(1200)).toBe("1,2 s");
    expect(formatMs(2000)).toBe("2 s");
    expect(formatMs(null)).toBe("—");
  });

  it("uses the design-system countdown tiers", () => {
    expect(formatCountdown(14 * 60 * 1000 + 59_000)).toEqual({ text: "14:59", tone: "danger" });
    expect(formatCountdown(15 * 60 * 1000)).toEqual({ text: "15:00", tone: "warning" });
    expect(formatCountdown(30 * 60 * 1000)).toEqual({ text: "30:00", tone: "warning" });
    expect(formatCountdown(2 * 60 * 60 * 1000 + 15 * 60 * 1000)).toEqual({
      text: "2 h 15 min",
      tone: "calm",
    });
    expect(formatCountdown(30 * 60 * 60 * 1000)).toEqual({ text: "1 d 6 h", tone: "calm" });
    expect(formatCountdown(8 * 24 * 60 * 60 * 1000 + 6 * 60 * 60 * 1000)).toEqual({
      text: "8 d 6 h",
      tone: "calm",
    });
    expect(formatCountdown(0)).toEqual({ text: null, tone: "expired" });
    expect(formatCountdown(Number.NaN)).toEqual({ text: "—", tone: "calm" });
  });

  it("never prints 00:00 for an elapsed call", () => {
    expect(formatElapsed("2026-12-01T09:00:00-05:00", new Date("2026-12-01T09:00:00-05:00").getTime())).toBe(
      "<1 s",
    );
    expect(formatElapsed("2026-12-01T09:00:00-05:00", new Date("2026-12-01T09:00:12-05:00").getTime())).toBe(
      "12 s",
    );
    expect(
      formatElapsed("2026-12-01T09:00:00-05:00", new Date("2026-12-01T09:04:05-05:00").getTime()),
    ).toBe("4 min 05 s");
    expect(formatElapsed("not-a-date", Date.now())).toBe("—");
  });

  it("builds initials and short ids", () => {
    expect(initials("Ana María Torres")).toBe("AM");
    expect(initials(null)).toBe("");
    expect(shortId("CALL-123456789")).toBe("CALL-123");
  });
});
