import type { CallTurn } from "../../lib/api";
import { t } from "../../i18n/t";
import { formatMs } from "../../lib/format";

export function LatencyChips({ turn }: { turn: CallTurn }) {
  const chips = [
    turn.stt_ms !== null ? t("calls.latencyStt", { ms: formatMs(turn.stt_ms) }) : null,
    turn.llm_total_ms !== null ? t("calls.latencyLlm", { ms: formatMs(turn.llm_total_ms) }) : null,
    turn.tts_first_chunk_ms !== null
      ? t("calls.latencyTts", { ms: formatMs(turn.tts_first_chunk_ms) })
      : null,
    turn.first_audio_ms !== null
      ? t("calls.latencyFirstAudio", { ms: formatMs(turn.first_audio_ms) })
      : null,
  ].filter((chip): chip is string => Boolean(chip));
  if (chips.length === 0) return null;
  return (
    <p className="flex flex-wrap gap-x-2 type-caption tabular text-subtle" aria-label={t("calls.latency")}>
      {chips.map((chip) => (
        <span key={chip}>{chip}</span>
      ))}
    </p>
  );
}
