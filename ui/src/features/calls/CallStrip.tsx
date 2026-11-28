import clsx from "clsx";
import { Pause, Play } from "lucide-react";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import { t } from "../../i18n/t";
import type { CallDetail, CallTurn } from "../../lib/api";
import { formatDuration, formatElapsed } from "../../lib/format";

type Tone = "success" | "warning" | "danger" | "info" | "accent" | "neutral";

const STATES: Record<string, { label: string; tone: Tone }> = {
  idle: { label: t("calls.stripStateIdle"), tone: "neutral" },
  listening: { label: t("calls.stripStateListening"), tone: "accent" },
  thinking: { label: t("calls.stripStateThinking"), tone: "warning" },
  speaking: { label: t("calls.stripStateSpeaking"), tone: "success" },
  on_hold: { label: t("calls.stripStateOnHold"), tone: "info" },
  handoff: { label: t("calls.stripStateHandoff"), tone: "info" },
  ended: { label: t("calls.stripStateEnded"), tone: "neutral" },
};

function seedOf(text: string): number {
  let hash = 2166136261;
  for (let index = 0; index < text.length; index += 1) {
    hash ^= text.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  return hash >>> 0;
}

/**
 * Deterministic envelope for the call strip.
 *
 * Turn audio levels are not persisted, so the console derives a stable
 * envelope from the turn timings and text (labelled honestly in the tooltip).
 */
export function waveformBars(turns: CallTurn[], role: "caller" | "agent"): number[] {
  const bars: number[] = [];
  for (const turn of turns) {
    if (turn.role !== role || !turn.text.trim()) continue;
    const duration =
      turn.started_ms !== null && turn.ended_ms !== null
        ? Math.max(0, turn.ended_ms - turn.started_ms)
        : Math.max(600, turn.text.length * 40);
    const count = Math.max(3, Math.min(20, Math.round(duration / 180)));
    const seed = seedOf(`${turn.idx}:${turn.text}`);
    for (let index = 0; index < count; index += 1) {
      const byte = (seed >>> ((index * 5) % 24)) & 0xff;
      bars.push(Math.round((0.25 + (byte / 255) * 0.75) * 100) / 100);
    }
  }
  return bars;
}

function WaveRow({
  role,
  turns,
}: {
  role: "caller" | "agent";
  turns: CallTurn[];
}) {
  const bars = waveformBars(turns, role);
  const agent = role === "agent";
  return (
    <div className="flex min-w-0 items-center gap-2">
      <span className="w-14 shrink-0 type-caption text-subtle">
        {agent ? t("calls.stripAgent") : t("calls.stripCaller")}
      </span>
      <div
        role="img"
        aria-label={agent ? t("calls.stripLevelAriaAgent") : t("calls.stripLevelAriaPatient")}
        className="flex h-7 min-w-0 flex-1 items-center gap-px overflow-hidden"
      >
        {bars.length === 0 ? (
          <span className="h-px w-full bg-border" aria-hidden="true" />
        ) : (
          bars.map((value, index) => (
            <span
              key={`${role}-${index}`}
              aria-hidden="true"
              className={clsx("min-h-[2px] flex-1 rounded-pill", agent ? "bg-accent" : "bg-subtle")}
              style={{ height: `${Math.round(value * 100)}%` }}
            />
          ))
        )}
      </div>
    </div>
  );
}

export function CallStrip({
  call,
  now,
  onPlayRecording,
  playing = false,
}: {
  call: CallDetail;
  now: number;
  onPlayRecording?: () => void;
  playing?: boolean;
}) {
  const state =
    STATES[call.state ?? (call.status === "active" ? "listening" : "ended")] ?? {
      label: t("calls.stripStateEnded"),
      tone: "neutral" as Tone,
    };
  const elapsed =
    call.status === "active" ? formatElapsed(call.started_at, now) : formatDuration(call.duration_ms);
  return (
    <section
      data-testid="call-strip"
      data-state={call.state ?? (call.status === "active" ? "listening" : "ended")}
      className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-2 border-b border-border bg-surface px-4 py-2"
    >
      <div className="flex shrink-0 items-center gap-2">
        <Badge tone={state.tone}>{state.label}</Badge>
        <span className="type-caption tabular text-subtle">{elapsed}</span>
      </div>
      <div
        className="flex min-w-0 flex-1 flex-col gap-0.5"
        title={t("calls.stripEnvelopeTooltip")}
      >
        <WaveRow role="caller" turns={call.turns} />
        <WaveRow role="agent" turns={call.turns} />
      </div>
      {call.recording_available && onPlayRecording ? (
        <Button
          size="sm"
          variant="secondary"
          icon={playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
          aria-label={playing ? t("calls.stripRecordingPlaying") : t("calls.stripRecording")}
          tooltip={t("calls.stripRecordingTooltip")}
          onClick={onPlayRecording}
        >
          {playing ? t("calls.stripRecordingPlaying") : t("calls.stripRecording")}
        </Button>
      ) : null}
    </section>
  );
}
