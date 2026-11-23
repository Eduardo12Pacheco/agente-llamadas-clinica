import { ChatBubble } from "../../components/ChatBubble";
import { EmptyState } from "../../components/States";
import { t } from "../../i18n/t";
import type { CallTurn } from "../../lib/api";
import { formatTime } from "../../lib/format";
import { LatencyChips } from "./LatencyChips";

export function Transcript({ turns }: { turns: CallTurn[] }) {
  if (turns.length === 0) {
    return <EmptyState title={t("calls.noTranscript")} />;
  }
  return (
    <div className="flex flex-col gap-3 p-4">
      {turns.map((turn) => (
        <ChatBubble
          key={turn.idx}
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
          timestamp={turn.role === "system" ? undefined : formatTime(new Date().toISOString())}
          interrupted={turn.interrupted}
          latency={turn.role === "agent" ? <LatencyChips turn={turn} /> : undefined}
        />
      ))}
    </div>
  );
}
