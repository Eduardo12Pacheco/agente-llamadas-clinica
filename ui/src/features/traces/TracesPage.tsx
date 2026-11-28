import { Activity } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Card } from "../../components/Card";
import { EmptyState, ErrorBanner, Skeleton } from "../../components/States";
import { TraceTimeline, type TraceSpan } from "../../components/TraceTimeline";
import { t } from "../../i18n/t";
import { api, type Trace } from "../../lib/api";
import { formatDateTime, formatMs } from "../../lib/format";
import { useListNavigation } from "../../lib/keys";
import { useQuery } from "@tanstack/react-query";

const VOICE_ORDER = ["endpoint", "stt", "llm", "tts"];

function spanName(name: string): string {
  return name
    .replace(/^node_/, "")
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function orderedSpans(spans: TraceSpan[]): TraceSpan[] {
  const voice = VOICE_ORDER.map((prefix) =>
    spans.find((span) => span.name.toLowerCase() === prefix),
  ).filter((span): span is TraceSpan => span !== undefined);
  const rest = spans.filter((span) => !voice.includes(span));
  return [...voice, ...rest];
}

function toTimeline(trace: Trace): TraceSpan[] {
  return orderedSpans(
    trace.spans.map((span) => ({
      name: spanName(span.name),
      duration_ms: span.duration_ms ?? Math.max(0, (span.end_ms ?? 0) - (span.start_ms ?? 0)),
      status: span.status ?? (span.ok === false ? "error" : "ok"),
      detail: span.data ?? span.detail,
    })),
  );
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
                <li key={row.id}>
                  <button
                    type="button"
                    onClick={() => setSelected(row.id)}
                    aria-current={selected === row.id ? "true" : undefined}
                    aria-label={t("traces.open", { call: row.call_id })}
                    className="flex w-full flex-col gap-1 border-b border-border px-4 py-2 text-left hover:bg-surface-2 aria-[current=true]:bg-accent-soft"
                  >
                    <span className="flex items-center justify-between gap-2 type-small">
                      <span className="mono truncate" title={row.call_id}>{row.call_id}</span>
                      <span className="tabular text-muted">{formatMs(row.duration_ms)}</span>
                    </span>
                    <span className="type-caption text-muted">
                      {formatDateTime(row.started_at)} · {row.model}
                      {row.turn_idx !== null ? ` · ${t("traces.turn")} ${row.turn_idx + 1}` : ""}
                    </span>
                  </button>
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
              <p className="type-caption text-subtle">
                {detail.data.call_id} · {formatDateTime(detail.data.started_at)}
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
              <Card title={t("traces.voiceSpans")}>
                <TraceTimeline spans={toTimeline(detail.data).filter((span) => VOICE_ORDER.includes(span.name.toLowerCase()))} />
              </Card>
              <Card title={t("traces.graphSpans")}>
                {toTimeline(detail.data).filter((span) => !VOICE_ORDER.includes(span.name.toLowerCase())).length === 0 ? (
                  <p className="type-small text-muted">{t("traces.noSpans")}</p>
                ) : (
                  <TraceTimeline spans={toTimeline(detail.data).filter((span) => !VOICE_ORDER.includes(span.name.toLowerCase()))} />
                )}
              </Card>
              <Card title={t("traces.model")}>
                <dl className="grid grid-cols-[170px_1fr] gap-x-3 gap-y-2 type-small">
                  <dt className="text-muted">{t("traces.call")}</dt>
                  <dd className="mono">{detail.data.call_id}</dd>
                  <dt className="text-muted">{t("traces.model")}</dt>
                  <dd>{detail.data.model}</dd>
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
