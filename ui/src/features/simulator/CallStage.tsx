import { Mic, MicOff, PhoneOff } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ChatBubble } from "../../components/ChatBubble";
import { Composer } from "../../components/Composer";
import { Button } from "../../components/Button";
import { EmptyState, ErrorBanner } from "../../components/States";
import { Select } from "../../components/Select";
import { t, type MessageKey } from "../../i18n/t";
import { formatElapsed, formatMs } from "../../lib/format";
import type { InputDevice } from "../../audio/devices";
import { CallRing } from "./CallRing";
import { DtmfKeypad } from "./DtmfKeypad";
import type { SessionError, SessionState, SimLatency, TranscriptEntry } from "./useCallSession";

const STATE_LABELS: Record<SessionState, MessageKey> = {
  idle: "sim.stateIdle",
  connecting: "sim.stateConnecting",
  listening: "sim.stateListening",
  thinking: "sim.stateThinking",
  speaking: "sim.stateSpeaking",
  ended: "sim.stateEnded",
  error: "sim.stateError",
};

function latencyValue(value: number | null | undefined): string {
  // A text-injected turn has no endpoint or STT work: show "—", never "0 ms"
  // (DESIGN §10 demo realism, D12).
  return value !== null && value !== undefined && value > 0 ? formatMs(value) : "—";
}

export function LatencyBar({ latency }: { latency: SimLatency }) {
  return (
    <p
      className="flex flex-wrap gap-x-2 type-caption tabular text-subtle"
      aria-label={t("sim.latency")}
    >
      <span>{t("sim.latencyEndpoint", { ms: latencyValue(latency.endpoint_ms) })}</span>
      <span>{t("sim.latencyStt", { ms: latencyValue(latency.stt_ms) })}</span>
      <span>{t("sim.latencyLlm", { ms: latencyValue(latency.llm_total_ms) })}</span>
      <span>{t("sim.latencyTts", { ms: latencyValue(latency.tts_first_chunk_ms) })}</span>
      <span>{t("sim.latencyFirstAudio", { ms: latencyValue(latency.first_audio_ms) })}</span>
    </p>
  );
}

function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active]);
  return now;
}

export interface CallStageProps {
  state: SessionState;
  startedAt: string | null;
  active: boolean;
  transcript: TranscriptEntry[];
  latestLatency: SimLatency | null;
  degraded: string[];
  error: SessionError | null;
  muted: boolean;
  levelDb: number;
  devices: InputDevice[];
  inputDevice: string;
  scenarioLabel?: string | null;
  readOnly?: boolean;
  onStart: () => void;
  onHangup: () => void;
  onToggleMute: () => void;
  onDigit: (digit: string) => void;
  onSendText: (text: string) => void;
  onDeviceChange: (deviceId: string) => void;
}

export function CallStage({
  state,
  startedAt,
  active,
  transcript,
  latestLatency,
  degraded,
  error,
  muted,
  levelDb,
  devices,
  inputDevice,
  scenarioLabel,
  readOnly = false,
  onStart,
  onHangup,
  onToggleMute,
  onDigit,
  onSendText,
  onDeviceChange,
}: CallStageProps) {
  const now = useNow(active);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [transcript.length]);

  const errorMessage =
    error?.code === "mic-denied"
      ? t("sim.micDenied")
      : error?.code === "socket-closed"
        ? t("sim.socketClosed")
        : error?.message
          ? t("sim.serverError", { message: error.message })
          : null;

  return (
    <section data-pane="call-stage" className="flex min-h-0 flex-1 flex-col">
      <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-border px-6">
        <div className="min-w-0">
          <h1 className="type-h1 truncate">{t("sim.title")}</h1>
          <p className="truncate type-small text-muted">
            {scenarioLabel ? t("sim.scenarioRunning", { title: scenarioLabel }) : t("sim.subtitle")}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <p className="type-small text-muted" aria-live="polite">
            {t(STATE_LABELS[state])}
          </p>
          <p className="type-caption tabular text-subtle">
            {startedAt ? formatElapsed(startedAt, now) : "—"}
          </p>
        </div>
      </header>

      <div className="scroll-pane flex min-h-0 flex-1 flex-col gap-4 p-6">
        {errorMessage ? (
          <ErrorBanner
            message={errorMessage}
            onRetry={error?.code === "mic-denied" ? onStart : onStart}
            retryLabel={error?.code === "mic-denied" ? t("sim.micRetry") : t("states.retry")}
          />
        ) : null}
        {degraded.length > 0 ? (
          <p
            role="status"
            className="rounded-md border border-warning/40 bg-warning-soft px-4 py-2 type-small text-warning-fg"
          >
            {t("sim.degraded", { components: degraded.join(", ") })}
          </p>
        ) : null}

        <div className="flex flex-col items-center gap-3">
          <CallRing state={state} active={active} levelDb={levelDb} onStart={onStart} onHangup={onHangup} />
          <div className="flex w-full max-w-xl flex-wrap items-end justify-center gap-2">
            <div className="w-full max-w-80 min-w-52 flex-1">
              <Select
                label={t("sim.device")}
                value={inputDevice}
                onValueChange={onDeviceChange}
                options={[
                  { value: "", label: t("sim.deviceDefault") },
                  ...devices.map((device) => ({ value: device.deviceId, label: device.label })),
                ]}
              />
            </div>
            {active && !readOnly ? (
              <>
                <Button
                  variant="ghost"
                  iconOnly
                  aria-label={muted ? t("sim.unmute") : t("sim.mute")}
                  tooltip={muted ? t("sim.unmute") : t("sim.mute")}
                  icon={muted ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                  onClick={onToggleMute}
                />
                <Button
                  variant="danger"
                  icon={<PhoneOff className="h-4 w-4" />}
                  onClick={onHangup}
                >
                  {t("sim.hangup")}
                </Button>
              </>
            ) : null}
          </div>
          {muted ? <p className="type-caption text-warning-fg">{t("sim.muted")}</p> : null}
          <DtmfKeypad disabled={!active} onDigit={onDigit} />
        </div>

        <div className="flex items-center justify-between gap-3">
          <h2 className="type-h3">{t("sim.transcript")}</h2>
          {latestLatency ? <LatencyBar latency={latestLatency} /> : null}
        </div>
        <div className="flex min-h-40 flex-col gap-2" aria-live="polite">
          {transcript.length === 0 ? (
            <EmptyState title={t("sim.transcriptEmpty")} />
          ) : (
            transcript.map((entry) => (
              <ChatBubble
                key={entry.id}
                role={entry.role}
                text={entry.text}
                caption={entry.role === "agent" ? t("calls.agent") : t("calls.caller")}
                latency={entry.latency ? <LatencyBar latency={entry.latency} /> : null}
              />
            ))
          )}
          <div ref={bottomRef} />
        </div>
      </div>

      <Composer
        onSend={onSendText}
        disabled={!active}
        placeholder={t("sim.typeInstead")}
      />
    </section>
  );
}
