import { AlertCircle, ShieldCheck } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Badge, RiskBadge } from "../../components/Badge";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { Dialog } from "../../components/Dialog";
import { EmptyState, ErrorBanner, Skeleton } from "../../components/States";
import { Textarea } from "../../components/Textarea";
import { useToast } from "../../components/Toast";
import { t } from "../../i18n/t";
import { useListNavigation } from "../../lib/keys";
import { formatCountdown } from "../../lib/format";
import { ruleLabel, toolLabel } from "../../lib/labels";
import { useEventStream } from "../../lib/sse";
import { useNow } from "../../lib/ticker";
import { useApprovalDecision, useApprovals } from "./useApprovals";

export function ApprovalsPage() {
  const approvals = useApprovals();
  const decision = useApprovalDecision();
  const now = useNow(1000, (approvals.data?.length ?? 0) > 0);
  const { events } = useEventStream();
  const toast = useToast();
  const [selected, setSelected] = useState<string | null>(null);
  const [rejecting, setRejecting] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [reasonError, setReasonError] = useState(false);

  const rows = useMemo(
    () => [...(approvals.data ?? [])].sort((a, b) => a.expires_at.localeCompare(b.expires_at)),
    [approvals.data],
  );

  useEffect(() => {
    const last = events.at(-1);
    if (last && ["approval.requested", "approval.decided", "approval.expired"].includes(last.type)) {
      void approvals.refetch();
    }
  }, [events, approvals]);

  useListNavigation({
    ids: rows.map((row) => row.id),
    selected,
    onSelect: setSelected,
    enabled: rows.length > 0,
  });

  const rejectingRow = rows.find((row) => row.id === rejecting) ?? null;

  const submitReject = () => {
    if (!rejectingRow) return;
    if (!reason.trim()) {
      setReasonError(true);
      return;
    }
    decision.mutate(
      { id: rejectingRow.id, decision: "reject", reason: reason.trim() },
      {
        onSuccess: () => {
          toast.push(t("approvals.rejectedToast"));
          setRejecting(null);
          setReason("");
        },
      },
    );
  };

  const approve = (id: string) => {
    decision.mutate(
      { id, decision: "approve" },
      { onSuccess: () => toast.push(t("approvals.approvedToast")) },
    );
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="flex min-h-14 items-center justify-between gap-4 border-b border-border px-6 py-2">
        <div>
          <h1 className="type-h1">{t("approvals.title")}</h1>
          <p className="type-small text-muted">
            {t("approvals.pendingCount", { count: rows.length })}
          </p>
        </div>
      </header>
      <div className="scroll-pane min-h-0 flex-1 p-6">
        {approvals.isLoading ? (
          <Skeleton rows={3} />
        ) : approvals.isError ? (
          <ErrorBanner
            message={t("approvals.error")}
            retryLabel={t("states.retry")}
            onRetry={() => void approvals.refetch()}
          />
        ) : rows.length === 0 ? (
          <div className="flex flex-1 items-center justify-center">
            <EmptyState title={t("approvals.empty")} icon={<ShieldCheck />} />
          </div>
        ) : (
          <ul className="flex flex-col gap-3">
            {rows.map((row) => {
              // The API computes countdown_s with its own clock (a fixed demo clock in demo
              // mode), so count down from it instead of comparing expires_at to the browser clock.
              const remainingMs =
                row.countdown_s !== null
                  ? row.countdown_s * 1000 - Math.max(0, now - approvals.dataUpdatedAt)
                  : new Date(row.expires_at).getTime() - now;
              const countdown = formatCountdown(remainingMs);
              const expired = countdown.tone === "expired";
              const countdownTone =
                countdown.tone === "danger" || countdown.tone === "expired"
                  ? "text-danger-fg"
                  : countdown.tone === "warning"
                    ? "text-warning-fg"
                    : "text-subtle";
              return (
                <li key={row.id}>
                  <Card
                    className={selected === row.id ? "border-accent" : undefined}
                    title={
                      <span className="flex items-center gap-2">
                        <RiskBadge risk={row.risk} />
                        <span>{row.action_text || row.human_text}</span>
                      </span>
                    }
                    action={
                      <div className="flex items-center gap-2">
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => {
                            setRejecting(row.id);
                            setReason("");
                            setReasonError(false);
                          }}
                        >
                          {t("approvals.reject")}
                        </Button>
                        <Button
                          size="sm"
                          variant="primary"
                          disabled={expired || decision.isPending}
                          onClick={() => approve(row.id)}
                        >
                          {t("approvals.approve")}
                        </Button>
                      </div>
                    }
                  >
                    <div className="flex flex-wrap items-center gap-x-6 gap-y-2 type-small">
                      <span>
                        <span className="text-muted">{t("approvals.patient")}: </span>
                        {row.patient_name ?? t("approvals.unknownPatient")}
                      </span>
                      <span>
                        <span className="text-muted">{t("approvals.tool")}: </span>
                        {toolLabel(row.tool)}{" "}
                        <span className="mono type-caption text-subtle">{row.tool}</span>
                      </span>
                      <span>
                        <span className="text-muted">{t("approvals.rule")}: </span>
                        {row.rule_id ? (
                          ruleLabel(row.rule_id) !== row.rule_id ? (
                            <>
                              {ruleLabel(row.rule_id)}{" "}
                              <span className="mono type-caption text-subtle">{row.rule_id}</span>
                            </>
                          ) : (
                            <span className="mono">{row.rule_id}</span>
                          )
                        ) : (
                          t("approvals.noRule")
                        )}
                      </span>
                      <Badge tone={row.call_active ? "warning" : "neutral"}>
                        {row.call_active ? t("approvals.callActive") : t("approvals.callFinished")}
                      </Badge>
                      <span
                        data-testid="approval-countdown"
                        className={`ml-auto tabular ${countdownTone}`}
                      >
                        {expired
                          ? t("approvals.expired")
                          : t("approvals.expires", { time: countdown.text ?? "—" })}
                      </span>
                    </div>
                    <details className="mt-3 rounded-sm border border-border bg-surface-2">
                      <summary className="cursor-pointer px-3 py-2 type-caption text-muted">
                        {t("approvals.agentUtterance")}
                      </summary>
                      <blockquote className="border-t border-border px-3 py-2 type-small text-text">
                        {row.human_text}
                      </blockquote>
                    </details>
                  </Card>
                </li>
              );
            })}
          </ul>
        )}
        {decision.isError ? (
          <div className="mt-4">
            <ErrorBanner message={t("approvals.decisionError")} retryLabel={t("states.retry")} />
          </div>
        ) : null}
      </div>

      <Dialog
        open={rejectingRow !== null}
        onOpenChange={(open) => {
          if (!open) setRejecting(null);
        }}
        title={t("approvals.rejectTitle")}
        description={
          rejectingRow?.action_text || rejectingRow?.human_text || t("approvals.rejectDescription")
        }
        closeLabel={t("actions.close")}
        actions={
          <>
            <Button variant="secondary" onClick={() => setRejecting(null)}>
              {t("actions.cancel")}
            </Button>
            <Button variant="primary" loading={decision.isPending} onClick={submitReject}>
              {t("approvals.rejectConfirm")}
            </Button>
          </>
        }
      >
        <Textarea
          label={t("approvals.rejectReason")}
          value={reason}
          error={reasonError ? t("approvals.rejectReasonRequired") : undefined}
          onChange={(event) => {
            setReason(event.target.value);
            if (event.target.value.trim()) setReasonError(false);
          }}
        />
        {decision.isError ? (
          <p className="mt-2 flex items-center gap-1 type-caption text-danger-fg">
            <AlertCircle className="h-3.5 w-3.5" aria-hidden="true" />
            {t("approvals.decisionError")}
          </p>
        ) : null}
      </Dialog>
    </div>
  );
}
