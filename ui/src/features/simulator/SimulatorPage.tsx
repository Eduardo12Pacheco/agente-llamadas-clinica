import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type CallEvent, type SimScenario } from "../../lib/api";
import { useEventStream } from "../../lib/sse";
import { ErrorBanner, OfflineBanner } from "../../components/States";
import { t } from "../../i18n/t";
import { listInputDevices, type InputDevice } from "../../audio/devices";
import { CallStage } from "./CallStage";
import { OperatorMiniPanel } from "./OperatorMiniPanel";
import { ScenarioList } from "./ScenarioList";
import {
  useCallSession,
  type SessionState,
  type SimLatency,
  type TranscriptEntry,
} from "./useCallSession";

function asString(value: unknown, fallback = ""): string {
  if (typeof value === "string") return value;
  if (typeof value === "number") return String(value);
  return fallback;
}

function mapScenarioState(value: string): SessionState | null {
  switch (value) {
    case "listening":
      return "listening";
    case "thinking":
    case "on_hold":
    case "handoff":
      return "thinking";
    case "speaking":
      return "speaking";
    case "ended":
      return "ended";
    default:
      return null;
  }
}

function scenarioLatencies(events: CallEvent[]): Map<number, SimLatency> {
  const result = new Map<number, SimLatency>();
  for (const event of events) {
    if (event.type !== "latency.turn") continue;
    const number = (key: string): number => Number(event.data[key] ?? 0);
    result.set(number("turn"), {
      turn: number("turn"),
      endpoint_ms: number("endpoint_ms"),
      stt_ms: number("stt_ms"),
      llm_first_token_ms: number("llm_first_token_ms"),
      llm_total_ms: number("llm_total_ms"),
      tts_first_chunk_ms: number("tts_first_chunk_ms"),
      first_audio_ms: number("first_audio_ms"),
    });
  }
  return result;
}

export function SimulatorPage() {
  const session = useCallSession();
  const [devices, setDevices] = useState<InputDevice[]>([]);
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [playingTitle, setPlayingTitle] = useState<string | null>(null);
  const [scenarioCallId, setScenarioCallId] = useState<string | null>(null);
  const [scenarioStartedAt, setScenarioStartedAt] = useState<string | null>(null);
  const [scenarioError, setScenarioError] = useState(false);

  const scenarios = useQuery({
    queryKey: ["sim-scenarios"],
    queryFn: api.simScenarios,
  });
  const ready = useQuery({ queryKey: ["ready"], queryFn: api.ready });

  useEffect(() => {
    let cancelled = false;
    if (!navigator.mediaDevices?.getUserMedia) return;
    listInputDevices()
      .then((items) => {
        if (!cancelled) setDevices(items);
      })
      .catch(() => {
        if (!cancelled) setDevices([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const showScenario = Boolean(playingId) && !session.active;
  const activeCallKey = showScenario
    ? scenarioCallId
    : session.callId ?? scenarioCallId;
  const { events } = useEventStream(
    activeCallKey ?? undefined,
    Boolean(activeCallKey),
  );
  const scenarioTurns = useMemo<TranscriptEntry[]>(() => {
    if (!scenarioCallId) return [];
    const latencies = scenarioLatencies(events);
    return events
      .filter(
        (event) =>
          event.type === "transcript.turn" &&
          event.call_id === scenarioCallId &&
          typeof event.data.text === "string" &&
          Boolean(event.data.text),
      )
      .map((event) => {
        const role = event.data.role === "caller" || event.data.role === "human" ? event.data.role : "agent";
        const turn = Number(event.data.turn ?? 0);
        return {
          id: event.id,
          role,
          text: asString(event.data.text),
          turn,
          latency: role === "agent" ? latencies.get(turn) ?? null : null,
        };
      });
  }, [events, scenarioCallId]);

  const scenarioState = useMemo<SessionState>(() => {
    if (!scenarioCallId) return "idle";
    let state: SessionState = "idle";
    for (const event of events) {
      if (event.call_id !== scenarioCallId) continue;
      if (event.type === "call.state") {
        const mapped = mapScenarioState(asString(event.data.value));
        if (mapped) state = mapped;
      }
      if (event.type === "call.ended") state = "ended";
    }
    return state;
  }, [events, scenarioCallId]);

  const scenarioLatestLatency = useMemo<SimLatency | null>(() => {
    const latencies = [...scenarioLatencies(events).values()];
    return latencies.at(-1) ?? null;
  }, [events]);

  const stageState: SessionState = showScenario
    ? scenarioState !== "idle"
      ? scenarioState
      : scenarioCallId
        ? "listening"
        : "connecting"
    : session.state;
  const stageActive = showScenario
    ? stageState !== "idle" && stageState !== "ended" && stageState !== "error"
    : session.active;

  const stopScenario = useCallback(() => {
    const callId = scenarioCallId;
    setPlayingId(null);
    setPlayingTitle(null);
    setScenarioCallId(null);
    setScenarioStartedAt(null);
    if (callId) {
      void api.hangup(callId).catch(() => undefined);
    }
  }, [scenarioCallId]);

  const startCall = useCallback(() => {
    setPlayingId(null);
    setPlayingTitle(null);
    setScenarioCallId(null);
    setScenarioError(false);
    void session.start();
  }, [session]);

  const playScenario = useCallback(async (scenario: SimScenario) => {
    setScenarioError(false);
    setPlayingId(scenario.id);
    setPlayingTitle(scenario.title);
    setScenarioCallId(null);
    setScenarioStartedAt(new Date().toISOString());
    try {
      const response = await api.playScenario(scenario.id);
      setScenarioCallId(response.call_id);
    } catch {
      setScenarioError(true);
      setPlayingId(null);
      setPlayingTitle(null);
      setScenarioStartedAt(null);
    }
  }, []);

  const offline = ready.data ? !ready.data.llm.ok : false;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {offline ? (
        <div className="px-6 pt-4">
          <OfflineBanner message={t("states.offlineModel")} linkLabel={t("states.offlineLink")} />
        </div>
      ) : null}
      {scenarioError ? (
        <div className="px-6 pt-4">
          <ErrorBanner
            message={t("sim.scenarioError")}
            onRetry={() => setScenarioError(false)}
            retryLabel={t("states.retry")}
          />
        </div>
      ) : null}
      <div className="flex min-h-0 flex-1 flex-col xl:flex-row">
        <aside className="w-full shrink-0 border-b border-border bg-surface p-4 xl:w-[300px] xl:border-b-0 xl:border-r">
          <ScenarioList
            scenarios={scenarios.data ?? []}
            loading={scenarios.isLoading}
            error={scenarios.isError}
            playingId={playingId}
            onPlay={(scenario) => void playScenario(scenario)}
            onRetry={() => void scenarios.refetch()}
          />
        </aside>
        <CallStage
          state={stageState}
          startedAt={showScenario ? scenarioStartedAt : session.startedAt}
          active={stageActive}
          transcript={showScenario ? scenarioTurns : session.transcript}
          latestLatency={showScenario ? scenarioLatestLatency : session.latestLatency}
          degraded={session.degraded}
          error={session.error}
          muted={session.muted}
          levelDb={session.levelDb}
          devices={devices}
          inputDevice={session.inputDevice}
          scenarioLabel={playingTitle}
          readOnly={showScenario}
          onStart={startCall}
          onHangup={showScenario ? stopScenario : session.hangup}
          onToggleMute={session.toggleMute}
          onDigit={session.sendDtmf}
          onSendText={session.sendText}
          onDeviceChange={session.setInputDevice}
        />
        <aside className="hidden w-[340px] shrink-0 border-l border-border bg-surface p-4 xl:block">
          <OperatorMiniPanel events={events} />
        </aside>
      </div>
    </div>
  );
}
