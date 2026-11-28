import { Activity } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Card } from "../../components/Card";
import { CopyButton, IdValue } from "../../components/IdValue";
import { EmptyState, ErrorBanner, Skeleton } from "../../components/States";
import { TraceTimeline, type TraceSpan } from "../../components/TraceTimeline";
import { t } from "../../i18n/t";
import { api, type TraceSpan as ApiTraceSpan } from "../../lib/api";
import { formatDateTime, formatMs } from "../../lib/format";
import { useListNavigation } from "../../lib/keys";
import { traceNodeLabel } from "../../lib/labels";
import { useQuery } from "@tanstack/react-query";

const VOICE_ORDER = ["endpoint", "stt", "llm", "tts"];
const STAGE_COLORS: Record<string, string> = {
  endpoint: "bg-subtle",
  stt: "bg-info",
  llm: "bg-accent",
  tts: "bg-warning",
};

function isVoiceSpan(span: ApiTraceSpan): boolean {
  return VOICE_ORDER.includes(span.name.toLowerCase());
}

export function orderedSpans(spans: TraceSpan[]): TraceSpan[] {
  const voice = VOICE_ORDER.map((prefix) =>
    spans.find((span) => span.name.toLowerCase() === prefix),
  ).filter((span): span is TraceSpan => span !== undefined);
  const rest = spans.filter((span) => !voice.includes(span));
  return [...voice, ...rest];
}

function toTimeline(spans: readonly ApiTraceSpan[]): TraceSpan[] {
  return spans.map((span) => ({
    name: traceNodeLabel(span.name),
    duration_ms: span.duration_ms ?? Math.max(0, (span.end_ms ?? 0) - (span.start_ms ?? 0)),
    status: span.status ?? (span.ok === false ? "error" : "ok"),
    detail: span.data ?? span.detail,
  }));
}

function VoiceWaterfall({ spans }: { spans: TraceSpan[] }) {
  const stages = spans
    .map((span) => ({ ...span, key: span.name.toLowerCase() }))
    .filter((span) => span.key in STAGE_COLORS && span.duration_ms > 0);
  const total = stages.reduce((sum, stage) => sum + stage.duration_ms, 0);
  if (total <= 0) return null;
  return (
    <div data-testid="voice-waterfall" className="flex flex-col gap-2">
      <div className="flex items-baseline justify-between gap-2 type-caption">
        <span className="font-medium tabular text-text">
          {t("traces.voiceFirstAudio", { value: formatMs(total) })}
        </span>
      </div>
      <div
        role="img"
        aria-label={stages
          .map((stage) => `${stage.name} ${formatMs(stage.duration_ms)}`)
          .join(", ")}
        className="flex h-2 w-full overflow-hidden rounded-pill bg-surface-2"
      >
        {stages.map((stage) => (
          <span
            key={stage.key}
            title={`${stage.name} ${formatMs(stage.duration_ms)}`}
            className={`h-full ${STAGE_COLORS[stage.key]}`}
            style={{ width: `${(stage.duration_ms / total) * 100}%` }}
          />
        ))}
      </div>
      <div className="grid grid-cols-2 gap-x-4 gap-y-1 type-caption xl:grid-cols-4">
        {stages.map((stage) => (
          <span key={stage.key} className="tabular text-muted">
            {`${stage.name} ${formatMs(stage.duration_ms)}`}
          </span>
        ))}
      </div>
    </div>
  );
}

function modelLabel(model: string): string {
  return model.includes("fake") ? t("topbar.modelFake") : model;
}

export function TracesPage() {
  const [searchParams] = useSearchParams();
  const callParam = searchParams.get("call");
  const turnParam = searchParams.get("turn");
  const traceParam = searchParams.get("trace");
  const [selected, setSelected] = useState<number | null>(null);
  const list = useQuery({ queryKey: ["traces", "list"], queryFn: () => api.traces({ limit: 100 }) });
  const callTraces = useQuery({
    queryKey: ["traces", "call", callParam],
    queryFn: () => api.traces({ call_id: callParam as string, limit: 100 }),
    enabled: Boolean(callParam),
  });
  const detail = useQuery({
    queryKey: ["trace", selected],
    queryFn: () => api.trace(selected as number),
    enabled: selected !== null,
  });

  const rows = useMemo(() => list.data ?? [], [list.data]);
  const rawSpans = useMemo(() => detail.data?.spans ?? [], [detail.data]);
  const voiceTimeline = useMemo(() => toTimeline(rawSpans.filter(isVoiceSpan)), [rawSpans]);
  const graphTimeline = useMemo(() => toTimeline(rawSpans.filter((span) => !isVoiceSpan(span))), [rawSpans]);
  useEffect(() => {
    if (selected === null && rows.length > 0 && rows[0]) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- select the first run once it loads
      setSelected(rows[0].id);
    }
  }, [rows, selected]);
  useEffect(() => {
    const fromCall = callTraces.data ?? [];
    if (!callParam || fromCall.length === 0) return;
    const match =
      traceParam !== null
        ? fromCall.find((trace) => String(trace.id) === traceParam)
        : turnParam !== null
          ? fromCall.find((trace) => String(trace.turn_idx) === turnParam)
          : undefined;
    const target = match ?? fromCall[0];
    if (!target) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- deep link from a decision chip
    setSelected(target.id);
  }, [callParam, traceParam, turnParam, callTraces.data]);

  useListNavigation({
    ids: rows.map((row) => String(row.id)),
    selected: selected === null ? null : String(selected),
    onSelect: (id) => setSelected(Number(id)),
    enabled: rows.length > 0,
  });

  return (
    <div className="flex min-h-0 flex-1">
      <section data-pane="trace-list" className="flex w-[320px] shrink-0 flex-col border-r border-border bg-surface">
        <header className="flex h-14 items-center border-b border-border px-4">
          <h1 className="type-h1">{t("traces.title")}</h1>
        </header>
        <div className="scroll-pane min-h-0 flex-1">
          {list.isLoading ? (
            <div className="p-3">
              <Skeleton rows={5} />
            </div>
          ) : list.isError ? (
            <div className="p-3">
              <ErrorBanner message={t("traces.error")} onRetry={() => void list.refetch()} retryLabel={t("states.retry")} />
            </div>
          ) : rows.length === 0 ? (
            <EmptyState title={t("traces.empty")} icon={<Activity />} />
          ) : (
            <ul>
              {rows.map((row) => (
                <li key={row.id} className="relative border-b border-border">
                  <button
                    type="button"
                    data-testid="trace-row"
                    onClick={() => setSelected(row.id)}
                    aria-current={selected === row.id ? "true" : undefined}
                    aria-label={t("traces.open", { call: row.call_id })}
                    className="flex w-full flex-col gap-1 px-4 py-2 pr-10 text-left hover:bg-surface-2 aria-[current=true]:bg-accent-soft"
                  >
                    <span className="flex items-center justify-between gap-2 type-small">
                      <span className="truncate font-medium">
                        {row.turn_idx !== null
                          ? t("traces.callTurn", { turn: row.turn_idx + 1 })
                          : t("traces.callOnly")}
                      </span>
                      <span
                        data-testid="trace-duration"
                        className="w-16 shrink-0 whitespace-nowrap text-right type-caption tabular text-muted"
                      >
                        {formatMs(row.duration_ms)}
                      </span>
                    </span>
                    <span className="flex min-w-0 items-center gap-2 type-caption text-muted">
                      <span className="mono" title={row.call_id}>
                        {row.call_id.slice(0, 8)}
                      </span>
                      <span className="shrink-0">{formatDateTime(row.started_at)}</span>
                    </span>
                    <span className="type-caption text-muted">{modelLabel(row.model)}</span>
                  </button>
                  <CopyButton
                    value={row.call_id}
                    className="absolute bottom-2 right-2 inline-flex h-5 w-5 items-center justify-center rounded-sm text-muted hover:bg-surface-2 focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]"
                  />
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      <section data-pane="trace-detail" className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between gap-3 border-b border-border px-6">
          <div className="min-w-0">
            <h2 className="type-h2 truncate">{t("traces.title")}</h2>
            {detail.data ? (
              <p className="flex min-w-0 items-center gap-2 type-caption text-subtle">
                <IdValue value={detail.data.call_id} />
                <span>{formatDateTime(detail.data.started_at)}</span>
              </p>
            ) : null}
          </div>
          {detail.data ? (
            <span className="type-caption tabular text-subtle">{formatMs(detail.data.duration_ms)}</span>
          ) : null}
        </header>
        <div className="scroll-pane min-h-0 flex-1 p-6">
          {selected === null ? (
            <p className="type-small text-muted">{t("traces.select")}</p>
          ) : detail.isLoading ? (
            <Skeleton rows={5} />
          ) : detail.isError ? (
            <ErrorBanner message={t("traces.detailError")} onRetry={() => void detail.refetch()} retryLabel={t("states.retry")} />
          ) : detail.data ? (
            <div className="flex flex-col gap-4">
              {voiceTimeline.length > 0 ? (
                <Card title={t("traces.voiceSpans")}>
                  <VoiceWaterfall spans={voiceTimeline} />
                </Card>
              ) : null}
              <Card title={t("traces.graphSpans")}>
                {graphTimeline.length === 0 ? (
                  <p className="type-small text-muted">{t("traces.noSpans")}</p>
                ) : (
                  <TraceTimeline spans={graphTimeline} />
                )}
              </Card>
              <Card title={t("traces.model")}>
                <dl className="grid grid-cols-[170px_1fr] gap-x-3 gap-y-2 type-small">
                  <dt className="text-muted">{t("traces.call")}</dt>
                  <dd><IdValue value={detail.data.call_id} /></dd>
                  <dt className="text-muted">{t("traces.model")}</dt>
                  <dd>{modelLabel(detail.data.model)}</dd>
                  <dt className="text-muted">{t("traces.tokens")}</dt>
                  <dd className="tabular">
                    {detail.data.tokens_in} / {detail.data.tokens_out}
                  </dd>
                </dl>
              </Card>
            </div>
          ) : null}
        </div>
      </section>
    </div>
  );
}
