import clsx from "clsx";
import type { ReactNode } from "react";
import { t } from "../../i18n/t";
import type { CallTurn } from "../../lib/api";
import { formatMs } from "../../lib/format";

export type WaterfallKey = "endpoint" | "stt" | "llm" | "tts";

export interface LatencySegment {
  key: WaterfallKey;
  label: string;
  ms: number;
}

const STAGES: Array<{ key: WaterfallKey; label: string; field: keyof CallTurn; color: string }> = [
  { key: "endpoint", label: t("calls.waterfallEndpoint"), field: "endpoint_ms", color: "bg-subtle" },
  { key: "stt", label: t("calls.waterfallStt"), field: "stt_ms", color: "bg-info" },
  { key: "llm", label: t("calls.waterfallLlm"), field: "llm_total_ms", color: "bg-accent" },
  {
    key: "tts",
    label: t("calls.waterfallTts"),
    field: "tts_first_chunk_ms",
    color: "bg-warning",
  },
];

export function latencySegments(turn: CallTurn): LatencySegment[] {
  const segments: LatencySegment[] = [];
  for (const stage of STAGES) {
    const raw = turn[stage.field];
    if (typeof raw !== "number" || !Number.isFinite(raw) || raw < 0) continue;
    segments.push({ key: stage.key, label: stage.label, ms: raw });
  }
  return segments;
}

/**
 * Slim stacked bar: endpointing → STT → LLM → TTS first chunk.
 * The headline keeps the user-facing number (`1.er audio`) and the timestamp
 * shares its meta line.
 */
export function LatencyWaterfall({
  turn,
  timestamp,
  action,
}: {
  turn: CallTurn;
  timestamp?: string;
  action?: ReactNode;
}) {
  const segments = latencySegments(turn);
  if (segments.length === 0) return null;
  const total = segments.reduce((sum, segment) => sum + segment.ms, 0);
  if (total <= 0) return null;
  const firstAudio = turn.first_audio_ms ?? total;
  const aria = t("calls.waterfallAria", {
    values: segments.map((segment) => `${segment.label} ${formatMs(segment.ms)}`).join(", "),
  });
  return (
    <div data-testid="latency-meta" className="mt-1 flex max-w-[280px] flex-col gap-1">
      <div className="flex items-baseline justify-between gap-2 type-caption tabular text-subtle">
        <span className="min-w-0 truncate">{timestamp ?? "—"}</span>
        <span className="shrink-0 font-medium text-text">
          {t("calls.latencyFirstAudio", { ms: formatMs(firstAudio) })}
        </span>
        {action}
      </div>
      <div
        role="img"
        aria-label={aria}
        className="flex h-1.5 w-full overflow-hidden rounded-pill bg-surface-2"
      >
        {segments.map((segment) => {
          const stage = STAGES.find((item) => item.key === segment.key);
          return (
            <span
              key={segment.key}
              title={t("calls.waterfallTitle", {
                stage: segment.label,
                value: formatMs(segment.ms),
              })}
              className={clsx("h-full", stage?.color)}
              style={{ width: `${(segment.ms / total) * 100}%` }}
            />
          );
        })}
      </div>
    </div>
  );
}
