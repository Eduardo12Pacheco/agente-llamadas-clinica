import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { ArrowLeft, Download, MoreHorizontal, PanelRight, PhoneOff, ScrollText, UserCheck } from "lucide-react";
import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Avatar } from "../../components/Avatar";
import { Badge, StatusBadge } from "../../components/Badge";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { LiveDot } from "../../components/LiveDot";
import { EmptyState, ErrorBanner, Skeleton } from "../../components/States";
import { t } from "../../i18n/t";
import { api, type CallDetail as CallDetailData, type CallTurn } from "../../lib/api";
import { formatDuration, formatTime } from "../../lib/format";
import { CallStrip } from "./CallStrip";
import { Transcript } from "./Transcript";
import { callerView } from "./caller";
import { useCallActions } from "./useCalls";

function statusLabel(call: CallDetailData): string {
  if (call.owner === "human") return t("calls.handoff");
  if (call.status === "active") return t("calls.listening");
  return t("calls.ended");
}

export function CallDetail({
  callId,
  call,
  loading,
  error,
  onRetry,
  onBack,
  onOpenContext,
}: {
  callId: string | null;
  call: CallDetailData | null;
  loading: boolean;
  error: boolean;
  onRetry: () => void;
  onBack: () => void;
  onOpenContext: () => void;
}) {
  const navigate = useNavigate();
  const { takeover, returnToAgent, hangup } = useCallActions(callId);
  const [summaryOpen, setSummaryOpen] = useState(true);
  const recordingRef = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [segmentEnd, setSegmentEnd] = useState<number | null>(null);

  if (!callId) {
    return (
      <div className="flex flex-1 items-center justify-center">
        <EmptyState title={t("calls.selectCall")} />
      </div>
    );
  }
  if (loading || !call) {
    if (error) {
      return (
        <div className="p-4">
          <ErrorBanner message={t("calls.error")} retryLabel={t("states.retry")} onRetry={onRetry} />
        </div>
      );
    }
    return (
      <div className="p-4">
        <Skeleton rows={6} />
      </div>
    );
  }

  const view = callerView(call);

  const stopAtSegmentEnd = () => {
    const audio = recordingRef.current;
    if (!audio) return;
    if (segmentEnd !== null && audio.currentTime >= segmentEnd) {
      audio.pause();
      setSegmentEnd(null);
      setPlaying(false);
    }
  };

  const playSegment = (turn: CallTurn) => {
    const audio = recordingRef.current;
    if (!audio || turn.started_ms === null) return;
    audio.currentTime = turn.started_ms / 1000;
    setSegmentEnd(turn.ended_ms === null ? null : turn.ended_ms / 1000);
    setPlaying(true);
    void audio.play().catch(() => setPlaying(false));
  };

  const toggleRecording = () => {
    const audio = recordingRef.current;
    if (!audio) return;
    if (playing) {
      audio.pause();
      setSegmentEnd(null);
      setPlaying(false);
      return;
    }
    setSegmentEnd(null);
    setPlaying(true);
    void audio.play().catch(() => setPlaying(false));
  };

  const download = () => {
    const text = call.turns.map((turn) => `${turn.role}: ${turn.text}`).join("\n");
    const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${call.id}.txt`;
    anchor.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div data-pane="call-detail" className="flex min-h-0 flex-1 flex-col bg-bg">
      <header className="flex h-14 shrink-0 items-center gap-3 border-b border-border bg-surface px-4">
        <Button
          iconOnly
          variant="ghost"
          aria-label={t("calls.back")}
          tooltip={t("calls.back")}
          icon={<ArrowLeft className="h-4 w-4" />}
          onClick={onBack}
          className="lg:hidden"
        />
        <Avatar name={call.verified ? call.patient_name : null} />
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h2 className="truncate type-h3" title={view.name}>{view.name}</h2>
            {call.verified ? <Badge tone="success">{t("calls.verified")}</Badge> : <Badge tone="warning">{t("calls.unverified")}</Badge>}
            <StatusBadge status={call.status} />
          </div>
          <p className="truncate type-caption tabular text-subtle" title={view.hint ?? undefined}>
            {formatTime(call.started_at)}
            {view.hint ? ` · ${view.hint}` : null}
          </p>
        </div>
        <div className="ml-auto flex items-center gap-2">
          <Button
            size="sm"
            variant="secondary"
            icon={<UserCheck className="h-4 w-4" />}
            onClick={() => takeover.mutate()}
            loading={takeover.isPending}
          >
            {t("calls.takeCall")}
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => returnToAgent.mutate()}
            loading={returnToAgent.isPending}
          >
            {t("calls.returnToAgent")}
          </Button>
          <DropdownMenu.Root>
            <DropdownMenu.Trigger asChild>
              <Button
                size="sm"
                variant="ghost"
                iconOnly
                aria-label={t("calls.moreActions")}
                tooltip={t("calls.moreActions")}
                icon={<MoreHorizontal className="h-4 w-4" />}
              />
            </DropdownMenu.Trigger>
            <DropdownMenu.Portal>
              <DropdownMenu.Content align="end" className="z-50 min-w-48 rounded-sm border border-border bg-surface p-1 shadow-pop">
                <DropdownMenu.Item
                  onSelect={() => hangup.mutate()}
                  className="flex h-8 cursor-pointer items-center gap-2 rounded-sm px-2 type-small outline-none data-[highlighted]:bg-surface-2"
                >
                  <PhoneOff className="h-4 w-4" aria-hidden="true" />
                  {t("calls.hangup")}
                </DropdownMenu.Item>
                <DropdownMenu.Item onSelect={download} className="flex h-8 cursor-pointer items-center gap-2 rounded-sm px-2 type-small outline-none data-[highlighted]:bg-surface-2">
                  <Download className="h-4 w-4" aria-hidden="true" />
                  {t("calls.downloadTranscript")}
                </DropdownMenu.Item>
                <DropdownMenu.Item
                  onSelect={onOpenContext}
                  className="flex h-8 cursor-pointer items-center gap-2 rounded-sm px-2 type-small outline-none data-[highlighted]:bg-surface-2"
                >
                  <PanelRight className="h-4 w-4" aria-hidden="true" />
                  {t("calls.contextOpen")}
                </DropdownMenu.Item>
                <DropdownMenu.Item
                  onSelect={() => navigate("/trazas")}
                  className="flex h-8 cursor-pointer items-center gap-2 rounded-sm px-2 type-small outline-none data-[highlighted]:bg-surface-2"
                >
                  <ScrollText className="h-4 w-4" aria-hidden="true" />
                  {t("calls.viewTrace")}
                </DropdownMenu.Item>
              </DropdownMenu.Content>
            </DropdownMenu.Portal>
          </DropdownMenu.Root>
        </div>
      </header>

      <CallStrip
        call={call}
        elapsedMs={call.duration_ms}
        onPlayRecording={call.recording_available ? toggleRecording : undefined}
        playing={playing}
      />
      {call.recording_available ? (
        <audio
          ref={recordingRef}
          src={api.recordingUrl(call.id)}
          data-testid="call-recording"
          className="hidden"
          onTimeUpdate={stopAtSegmentEnd}
          onEnded={() => setPlaying(false)}
        />
      ) : null}

      {call.status !== "active" && call.summary ? (
        <div className="p-4 pb-0">
          <Card
            title={t("calls.summary")}
            action={
              <Button size="sm" variant="ghost" onClick={() => setSummaryOpen((open) => !open)} aria-expanded={summaryOpen}>
                {summaryOpen ? t("actions.close") : t("actions.open")}
              </Button>
            }
          >
            {summaryOpen ? <p className="type-small">{call.summary}</p> : null}
          </Card>
        </div>
      ) : null}

      <div className="scroll-pane min-h-0 flex-1">
        <Transcript
          turns={call.turns}
          startedAt={call.started_at}
          callId={call.id}
          recordingAvailable={call.recording_available}
          onPlayTurn={playSegment}
        />
      </div>

      {call.status === "active" ? (
        <footer className="flex h-12 shrink-0 items-center gap-2 border-t border-border bg-surface px-4">
          <LiveDot label={t("calls.liveNow")} />
          <span className="type-small">{statusLabel(call)}</span>
          <span className="ml-auto type-caption tabular text-subtle">
            {formatDuration(call.duration_ms)}
          </span>
        </footer>
      ) : null}
    </div>
  );
}
