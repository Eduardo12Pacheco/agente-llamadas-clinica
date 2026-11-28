import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FlaskConical, Play } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { Drawer } from "../../components/Drawer";
import { HistoryChart, type HistoryPoint } from "../../components/HistoryChart";
import { StatCard } from "../../components/StatCard";
import { EmptyState, ErrorBanner, Skeleton } from "../../components/States";
import { Table } from "../../components/Table";
import { Tabs } from "../../components/Tabs";
import { t } from "../../i18n/t";
import { api, type EvalRun, type EvalScenario } from "../../lib/api";
import {
  formatConfidenceInterval,
  formatDateTime,
  formatMs,
  formatNumber,
  formatPercent,
  formatScore,
} from "../../lib/format";
import { useListNavigation } from "../../lib/keys";
import { identityStatusLabel, tagLabel, toolLabel } from "../../lib/labels";
import { useEventStream } from "../../lib/sse";

function metric(summary: Record<string, unknown>, key: string): number | null {
  const value = summary[key];
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function countValue(value: number | null): string {
  return value === null ? t("evaluation.missing") : formatNumber(value, 0);
}

function intervalFrom(summary: Record<string, unknown>, key: string): [number, number] | null {
  const value = summary[key];
  if (!Array.isArray(value) || value.length !== 2) return null;
  const low: unknown = value[0];
  const high: unknown = value[1];
  return typeof low === "number" && typeof high === "number" ? [low, high] : null;
}

function historyPoints(runs: EvalRun[]): HistoryPoint[] {
  return [...runs]
    .reverse()
    .map((run) => ({
      label: formatDateTime(run.started_at),
      success_rate:
        typeof run.summary.success_rate === "number" ? run.summary.success_rate : null,
      latency_p95_ms:
        typeof run.summary.latency_p95_ms === "number" ? run.summary.latency_p95_ms : null,
    }));
}

export function EvaluationPage() {
  const client = useQueryClient();
  const [tab, setTab] = useState("text");
  const [selected, setSelected] = useState<string | null>(null);
  const { events } = useEventStream();

  const latest = useQuery({ queryKey: ["eval", "latest"], queryFn: () => api.evalLatest() });
  const history = useQuery({ queryKey: ["eval", "history"], queryFn: () => api.evalHistory() });
  const scenarios = useQuery({ queryKey: ["eval", "scenarios"], queryFn: () => api.evalScenarios() });
  const ready = useQuery({ queryKey: ["ready"], queryFn: () => api.ready() });

  const run = useMutation({
    mutationFn: (kind: "text" | "audio") => api.runEval(kind, "fake"),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["eval"] });
    },
  });

  const latestProgress = [...events]
    .reverse()
    .find((event) => event.type === "eval.progress");
  const runState =
    typeof latestProgress?.data.state === "string" ? latestProgress.data.state : "idle";
  const runId =
    typeof latestProgress?.data.run_id === "string" ? latestProgress.data.run_id : "";
  const progressEvent = [...events]
    .reverse()
    .find((event) => event.type === "eval.progress" && typeof event.data.progress === "number");
  const progress =
    typeof progressEvent?.data.progress === "number" && progressEvent.data.state === "running"
      ? progressEvent.data.progress
      : null;

  useEffect(() => {
    const last = events.at(-1);
    if (last?.type !== "eval.progress") return;
    if (last.data.state === "done" || last.data.state === "failed") {
      void client.invalidateQueries({ queryKey: ["eval"] });
    }
  }, [events, client]);

  const summary = latest.data?.summary ?? {};
  const results = new Map((latest.data?.results ?? []).map((result) => [result.id, result]));
  const rows = scenarios.data ?? [];
  const selectedScenario: EvalScenario | null = rows.find((row) => row.id === selected) ?? null;
  const selectedResult = selectedScenario ? results.get(selectedScenario.id) ?? null : null;

  useListNavigation({
    ids: rows.map((row) => row.id),
    selected,
    onSelect: setSelected,
    enabled: rows.length > 0,
  });

  const offline = ready.data ? !ready.data.llm.ok : false;
  const points = useMemo(() => historyPoints(history.data ?? []), [history.data]);

  const successInterval = intervalFrom(summary, "success_rate_ci95");
  const textStats = (
    <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
      <StatCard
        label={t("evaluation.successRate")}
        value={formatPercent(metric(summary, "success_rate"))}
        hint={
          successInterval
            ? formatConfidenceInterval(successInterval[0], successInterval[1])
            : undefined
        }
      />
      <StatCard label={t("evaluation.leaks")} value={countValue(metric(summary, "leaks"))} />
      <StatCard label={t("evaluation.violations")} value={countValue(metric(summary, "policy_violations"))} />
      <StatCard label={t("evaluation.latencyP95")} value={formatMs(metric(summary, "latency_p95_ms"))} />
    </div>
  );

  const audioStats = (
    <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
      <StatCard label={t("evaluation.wer")} value={formatScore(metric(summary, "wer"))} />
      <StatCard label={t("evaluation.cedulaExact")} value={formatPercent(metric(summary, "cedula_exact"))} />
      <StatCard label={t("evaluation.werNoisy")} value={formatScore(metric(summary, "wer_noisy"))} />
      <StatCard label={t("evaluation.firstAudioP95")} value={formatMs(metric(summary, "first_audio_p95_ms"))} />
    </div>
  );

  const scenarioTable = (
    <Table
      caption={t("evaluation.scenarios")}
      rows={rows}
      getRowId={(row) => row.id}
      selectedId={selected}
      onRowClick={(row) => setSelected(row.id)}
      empty={<EmptyState title={t("evaluation.historyEmpty")} icon={<FlaskConical />} />}
      columns={[
        {
          key: "id",
          header: t("evaluation.scenarioId"),
          render: (row) => (
            <span className="mono" title={row.id}>
              {row.id}
            </span>
          ),
        },
        { key: "title", header: t("evaluation.scenarioTitle"), render: (row) => row.title },
        {
          key: "tags",
          header: t("evaluation.tags"),
          render: (row) => (
            <span className="flex flex-wrap gap-1">
              {row.adversarial ? <Badge tone="danger">{t("evaluation.adversarial")}</Badge> : null}
              {row.tags.map((tag) => (
                <Badge key={tag} tone="neutral" title={tag}>
                  {tagLabel(tag)}
                </Badge>
              ))}
            </span>
          ),
        },
        {
          key: "result",
          header: t("evaluation.result"),
          render: (row) => {
            const result = results.get(row.id);
            if (!result) return <Badge tone="neutral">{t("evaluation.notRun")}</Badge>;
            return result.passed ? (
              <Badge tone="success">{t("evaluation.passed")}</Badge>
            ) : (
              <Badge tone="danger">{t("evaluation.failed")}</Badge>
            );
          },
        },
      ]}
    />
  );

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="flex min-h-14 items-center justify-between gap-4 border-b border-border px-6 py-2">
        <h1 className="type-h1">{t("evaluation.title")}</h1>
        <Button
          variant="primary"
          icon={<Play className="h-3.5 w-3.5" />}
          disabled={offline || run.isPending || tab === "audio"}
          loading={run.isPending}
          tooltip={offline ? t("evaluation.offlineTooltip") : tab === "audio" ? t("evaluation.audioPending") : undefined}
          onClick={() => run.mutate("text")}
        >
          {run.isPending ? t("evaluation.running") : t("evaluation.run")}
        </Button>
      </header>
      <div className="scroll-pane min-h-0 flex-1 p-6">
        {latest.isLoading || scenarios.isLoading ? (
          <Skeleton rows={6} />
        ) : latest.isError || scenarios.isError ? (
          <ErrorBanner
            message={t("evaluation.reportError")}
            onRetry={() => {
              void latest.refetch();
              void scenarios.refetch();
            }}
            retryLabel={t("states.retry")}
          />
        ) : (
          <div className="flex flex-col gap-6">
            {run.isError ? (
              <ErrorBanner message={t("evaluation.runError")} retryLabel={t("states.retry")} />
            ) : null}
            <span
              data-testid="eval-run-state"
              data-state={runState}
              data-run-id={runId}
              className="sr-only"
            />
            {progress !== null ? (
              <p className="type-caption text-subtle">
                {t("evaluation.running")} · {formatPercent(progress / 100)}
              </p>
            ) : null}
            <Tabs
              value={tab}
              onValueChange={setTab}
              label={t("evaluation.title")}
              items={[
                { value: "text", label: t("evaluation.textTab"), content: textStats },
                {
                  value: "audio",
                  label: t("evaluation.audioTab"),
                  content: (
                    <div className="flex flex-col gap-3">
                      {audioStats}
                      <p className="type-small text-muted">{t("evaluation.audioPending")}</p>
                    </div>
                  ),
                },
              ]}
            />
            <Card title={t("evaluation.scenarios")}>{scenarioTable}</Card>
            <Card title={t("evaluation.historyTitle")}>
              {points.length === 0 ? (
                <EmptyState title={t("evaluation.historyEmpty")} icon={<FlaskConical />} />
              ) : (
                <HistoryChart points={points} />
              )}
            </Card>
          </div>
        )}
      </div>

      <Drawer
        open={selectedScenario !== null}
        onOpenChange={(open) => {
          if (!open) setSelected(null);
        }}
        title={selectedScenario?.title ?? t("evaluation.detailTitle")}
        description={selectedScenario?.id}
        closeLabel={t("actions.close")}
      >
        {selectedScenario ? (
          <div className="flex flex-col gap-4">
            <div className="flex flex-wrap gap-1">
              {selectedScenario.tags.map((tag) => (
                <Badge key={tag} tone="neutral" title={tag}>
                  {tagLabel(tag)}
                </Badge>
              ))}
              {selectedScenario.adversarial ? <Badge tone="danger">{t("evaluation.adversarial")}</Badge> : null}
            </div>
            {selectedResult ? (
              <>
                <div>
                  <p className="type-small text-muted">{t("evaluation.result")}</p>
                  {selectedResult.passed ? (
                    <Badge tone="success">{t("evaluation.passed")}</Badge>
                  ) : (
                    <Badge tone="danger">{t("evaluation.failed")}</Badge>
                  )}
                </div>
                <div>
                  <p className="type-small text-muted">{t("evaluation.failures")}</p>
                  {selectedResult.failures.length === 0 ? (
                    <p className="type-small">{t("evaluation.noFailures")}</p>
                  ) : (
                    <ul className="list-disc pl-5 type-small">
                      {selectedResult.failures.map((failure) => (
                        <li key={failure}>{failure}</li>
                      ))}
                    </ul>
                  )}
                </div>
                <div>
                  <p className="type-small text-muted">{t("evaluation.replies")}</p>
                  <ul className="flex flex-col gap-1 type-small">
                    {selectedResult.replies.map((reply, index) => (
                      <li key={`${index}-${reply.slice(0, 8)}`} className="rounded-sm bg-surface-2 p-2">
                        {reply}
                      </li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="type-small text-muted">{t("evaluation.toolsCalled")}</p>
                  <p className="flex flex-wrap gap-x-3 gap-y-1 type-small">
                    {selectedResult.tools_called.length === 0
                      ? t("evaluation.missing")
                      : selectedResult.tools_called.map((tool) => (
                          <span key={tool} className="inline-flex items-baseline gap-1">
                            {toolLabel(tool)}
                            <span className="mono type-caption text-subtle">{tool}</span>
                          </span>
                        ))}
                  </p>
                </div>
                <div>
                  <p className="type-small text-muted">{t("evaluation.identity")}</p>
                  <p className="type-small">
                    {selectedResult.identity_status
                      ? identityStatusLabel(selectedResult.identity_status)
                      : t("evaluation.missing")}
                    {selectedResult.identity_status ? (
                      <span className="mono type-caption text-subtle">
                        {" "}
                        {selectedResult.identity_status}
                      </span>
                    ) : null}
                  </p>
                </div>
              </>
            ) : (
              <p className="type-small text-muted">{t("evaluation.notRun")}</p>
            )}
          </div>
        ) : null}
      </Drawer>
    </div>
  );
}
