import { Play } from "lucide-react";
import { Button } from "../../components/Button";
import { ChatBubble } from "../../components/ChatBubble";
import { EmptyState } from "../../components/States";
import { t } from "../../i18n/t";
import type { CallTurn } from "../../lib/api";
import { formatTime } from "../../lib/format";
import { DecisionChips, systemEventsForDecisions } from "./DecisionChips";
import { LatencyWaterfall } from "./LatencyWaterfall";

function turnTimestamp(startedAt: string, turn: CallTurn): string | undefined {
  const base = new Date(startedAt).getTime();
  if (!Number.isFinite(base)) return undefined;
  const offset = turn.role === "agent" ? turn.started_ms : (turn.ended_ms ?? turn.started_ms);
  return formatTime(new Date(base + (offset ?? 0)).toISOString());
}

export function Transcript({
  turns,
  startedAt,
  callId,
  recordingAvailable = false,
  onPlayTurn,
}: {
  turns: CallTurn[];
  startedAt: string;
  callId: string;
  recordingAvailable?: boolean;
  onPlayTurn?: (turn: CallTurn) => void;
}) {
  if (turns.length === 0) {
    return <EmptyState title={t("calls.noTranscript")} />;
  }
  return (
    <div className="flex flex-col gap-3 p-4">
      {turns.map((turn) => {
        const timestamp = turnTimestamp(startedAt, turn);
        const systemEvents =
          turn.role === "agent" ? systemEventsForDecisions(turn.decisions ?? []) : [];
        const recordButton =
          turn.role === "agent" &&
          recordingAvailable &&
          onPlayTurn &&
          turn.started_ms !== null &&
          turn.ended_ms !== null ? (
            <Button
              size="sm"
              variant="ghost"
              iconOnly
              aria-label={t("calls.turnPlayAria", { turn: turn.idx + 1 })}
              tooltip={t("calls.turnPlay")}
              icon={<Play className="h-3.5 w-3.5" />}
              onClick={() => onPlayTurn(turn)}
            />
          ) : null;
        const agentMeta =
          turn.role === "agent" ? (
            <div className="flex flex-col gap-0.5">
              <DecisionChips callId={callId} turn={turn} />
              <LatencyWaterfall turn={turn} timestamp={timestamp} action={recordButton} />
            </div>
          ) : undefined;
        return (
          <div key={turn.idx} className="flex flex-col gap-1">
            {systemEvents.map((event, index) => (
              <ChatBubble
                key={`${turn.idx}-event-${index}`}
                role="system"
                text={event.text}
                details={
                  event.details ? (
                    <p className="mono type-caption text-muted">{event.details}</p>
                  ) : undefined
                }
              />
            ))}
            <ChatBubble
              role={turn.role}
              text={turn.text}
              caption={
                turn.role === "agent"
                  ? t("calls.agent")
                  : turn.role === "human"
                    ? t("calls.human")
                    : turn.role === "system"
                      ? t("calls.system")
                      : undefined
              }
              timestamp={turn.role === "agent" ? undefined : timestamp}
              interrupted={turn.interrupted}
              latency={agentMeta}
            />
          </div>
        );
      })}
    </div>
  );
}
