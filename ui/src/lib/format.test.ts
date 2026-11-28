import { describe, expect, it } from "vitest";
import {
  formatConfidenceInterval,
  formatCountdown,
  formatDate,
  formatDateTime,
  formatDuration,
  formatElapsed,
  formatMs,
  formatNumber,
  formatPercent,
  formatScore,
  formatTime,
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
    expect(formatMs(0)).toBe("0 ms");
    expect(formatMs(0.4)).toBe("<1 ms");
    expect(formatMs(1200)).toBe("1,2 s");
    expect(formatMs(2000)).toBe("2 s");
    expect(formatMs(null)).toBe("—");
  });

  it("uses es-EC dates and times from one shared module (DESIGN §10)", () => {
    expect(formatDate("2026-12-01T14:00:00-05:00")).toBe("1 dic 2026");
    expect(formatTime("2026-12-01T09:00:00-05:00")).toBe("09:00");
    expect(formatDateTime("2026-12-01T09:00:00-05:00")).toBe("1 dic 2026, 09:00");
    expect(formatDateTime("2026-12-01T14:00:00-05:00")).toBe("1 dic 2026, 14:00");
    expect(formatDateTime("not-a-date")).toBe("—");
  });

  it("uses es-EC decimals, percentages and scores (DESIGN §10)", () => {
    expect(formatNumber(1234)).toBe("1.234");
    expect(formatNumber(0.1234, 2)).toBe("0,12");
    expect(formatPercent(0.762)).toBe("76,2\u00A0%");
    expect(formatPercent(1)).toBe("100,0\u00A0%");
    expect(formatPercent(null)).toBe("—");
    expect(formatScore(0.1234)).toBe("0,12");
    expect(formatScore(0.5)).toBe("0,50");
    expect(formatScore(null)).toBe("—");
    expect(formatConfidenceInterval(0.67, 0.82)).toBe("IC 95\u00A0%: 0,67–0,82");
    expect(formatConfidenceInterval(null, 0.82)).toBe("—");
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
