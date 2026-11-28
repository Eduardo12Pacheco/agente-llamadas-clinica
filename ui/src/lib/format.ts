const TZ = "America/Guayaquil";
const NBSP = "\u00A0";

const timeFormat = new Intl.DateTimeFormat("es-EC", {
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
  timeZone: TZ,
});

const dateFormat = new Intl.DateTimeFormat("es-EC", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: TZ,
});

const dateTimeFormat = new Intl.DateTimeFormat("es-EC", {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
  timeZone: TZ,
});

export type CountdownTone = "calm" | "warning" | "danger" | "expired";

export interface Countdown {
  /** Null when there is no number to show (expired). */
  text: string | null;
  tone: CountdownTone;
}

/** es-EC number with a fixed number of decimals (comma decimal separator). */
export function formatNumber(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat("es-EC", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value);
}

/** DESIGN §10 percentages: one decimal and a non-breaking space before %. */
export function formatPercent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${formatNumber(value * 100, digits)}${NBSP}%`;
}

/** Scores/WER use two decimals and never the four decimals of raw reports. */
export function formatScore(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return formatNumber(value, digits);
}

/** DESIGN §10 confidence interval: `IC 95 %: 0,67–0,82`. */
export function formatConfidenceInterval(
  low: number | null | undefined,
  high: number | null | undefined,
): string {
  if (
    low === null ||
    low === undefined ||
    high === null ||
    high === undefined ||
    !Number.isFinite(low) ||
    !Number.isFinite(high)
  ) {
    return "—";
  }
  return `IC 95${NBSP}%: ${formatNumber(low, 2)}–${formatNumber(high, 2)}`;
}

export function formatTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? "—" : timeFormat.format(date);
}

export function formatDate(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? "—" : dateFormat.format(date);
}

/** DESIGN §10 dates: `1 dic 2026, 09:00` (no seconds, no a. m.). */
export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? "—" : dateTimeFormat.format(date);
}

/**
 * DESIGN §9 durations: `<1 s`, `12 s`, `4 min 05 s`, `2 h 15 min`.
 * A real event never renders as `00:00`.
 */
export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined || !Number.isFinite(ms)) return "—";
  const totalMs = Math.max(0, ms);
  if (totalMs < 1000) return "<1 s";
  const totalSeconds = Math.floor(totalMs / 1000);
  if (totalSeconds < 60) return `${totalSeconds} s`;
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  if (minutes < 60) return `${minutes} min ${String(seconds).padStart(2, "0")} s`;
  const hours = Math.floor(minutes / 60);
  return `${hours} h ${String(minutes % 60).padStart(2, "0")} min`;
}

export function formatElapsed(startedAt: string, nowMs: number): string {
  const started = new Date(startedAt).getTime();
  if (Number.isNaN(started)) return "—";
  return formatDuration(Math.max(0, nowMs - started));
}

/**
 * Latencies use exactly one unit: `420 ms` below a second, `1,2 s` above.
 * Components must not append their own unit.
 */
export function formatMs(ms: number | null | undefined): string {
  if (ms === null || ms === undefined || !Number.isFinite(ms)) return "—";
  const value = Math.max(0, ms);
  if (value === 0) return "0 ms";
  if (value < 1) return "<1 ms";
  if (value < 1000) return `${Math.round(value)} ms`;
  const seconds = formatNumber(value / 1000, 1);
  return seconds.endsWith(",0") ? `${seconds.slice(0, -2)} s` : `${seconds} s`;
}

/**
 * DESIGN §9 countdowns: `mm:ss` under one hour (warning, then danger under
 * 15 minutes), `2 h 15 min`, `1 d 6 h`, `8 d 6 h`; expired has no number.
 */
export function formatCountdown(ms: number | null | undefined): Countdown {
  if (ms === null || ms === undefined || !Number.isFinite(ms)) {
    return { text: "—", tone: "calm" };
  }
  if (ms <= 0) return { text: null, tone: "expired" };
  if (ms < 60 * 60 * 1000) {
    const totalSeconds = Math.floor(ms / 1000);
    const minutes = Math.floor(totalSeconds / 60);
    const seconds = totalSeconds % 60;
    return {
      text: `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`,
      tone: ms < 15 * 60 * 1000 ? "danger" : "warning",
    };
  }
  if (ms < 24 * 60 * 60 * 1000) {
    const minutes = Math.floor(ms / (60 * 1000));
    return { text: `${Math.floor(minutes / 60)} h ${minutes % 60} min`, tone: "calm" };
  }
  const hours = Math.floor(ms / (60 * 60 * 1000));
  return { text: `${Math.floor(hours / 24)} d ${hours % 24} h`, tone: "calm" };
}

export function initials(name: string | null | undefined): string {
  if (!name) return "";
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

export function shortId(id: string): string {
  return id.length > 8 ? id.slice(0, 8) : id;
}
