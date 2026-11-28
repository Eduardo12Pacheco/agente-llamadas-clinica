import { ShieldAlert, Ticket } from "lucide-react";
import { useEffect, useState } from "react";
import { Badge, DecisionBadge, RiskBadge } from "../../components/Badge";
import { Card } from "../../components/Card";
import { EmptyState } from "../../components/States";
import { t } from "../../i18n/t";
import type { CallEvent } from "../../lib/api";
import { formatCountdown } from "../../lib/format";
import { ruleLabel, toolLabel } from "../../lib/labels";

const APPROVAL_TTL_MS = 15 * 60 * 1000;

interface PendingApproval {
  id: string;
  tool: string;
  risk: string;
  rule: string | null;
  requestedAt: string;
}

function dataString(event: CallEvent, key: string): string | null {
  const value = event.data[key];
  return typeof value === "string" && value ? value : null;
}

function pendingApproval(events: CallEvent[]): PendingApproval | null {
  let pending: PendingApproval | null = null;
  for (const event of events) {
    if (event.type === "approval.requested") {
      const id = dataString(event, "approval_id");
      if (!id) continue;
      pending = {
        id,
        tool: dataString(event, "tool") ?? "—",
        risk: dataString(event, "risk") ?? "medium",
        rule: dataString(event, "rule_id"),
        requestedAt: event.ts,
      };
    }
    if (event.type === "approval.decided" || event.type === "approval.expired") {
      const id = dataString(event, "approval_id");
      if (!id || !pending || pending.id === id) pending = null;
    }
  }
  return pending;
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

export function OperatorMiniPanel({ events }: { events: CallEvent[] }) {
  const approval = pendingApproval(events);
  const now = useNow(Boolean(approval));
  const identity = [...events].reverse().find((event) => event.type === "identity.state");
  const handoff = [...events].reverse().find((event) => event.type === "handoff.created");
  const decisions = events.filter((event) => event.type === "policy.decision").slice(-5);
  const executed = events.filter((event) => event.type === "tool.call").slice(-5);
  const tools = decisions.length > 0 ? decisions : executed;

  const expiresAt = approval ? new Date(approval.requestedAt).getTime() + APPROVAL_TTL_MS : 0;
  const remaining = Math.max(0, expiresAt - now);
  const countdown = formatCountdown(remaining);
  const countdownLabel =
    countdown.tone === "expired"
      ? t("sim.approvalExpired")
      : t("sim.approvalExpires", { time: countdown.text ?? "—" });
  const countdownTone = countdown.tone === "danger" ? "text-danger-fg" : "text-warning-fg";
  const identityStatus = identity ? dataString(identity, "status") : null;

  return (
    <Card title={t("sim.operator")} className="h-full">
      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-1">
          <span className="type-caption text-subtle">{t("sim.identity")}</span>
          <div className="flex items-center gap-2">
            {identityStatus === "verified" ? (
              <Badge tone="success">{t("sim.identityVerified")}</Badge>
            ) : (
              <Badge tone="neutral">{t("sim.identityAnonymous")}</Badge>
            )}
            {identity && dataString(identity, "patient_id") ? (
              <span className="mono type-caption text-subtle">{dataString(identity, "patient_id")}</span>
            ) : null}
          </div>
        </div>

        <div className="flex flex-col gap-1">
          <span className="type-caption text-subtle">{t("sim.lastTools")}</span>
          {tools.length === 0 ? (
            <p className="type-small text-muted">{t("sim.noTools")}</p>
          ) : (
            <ul className="flex flex-col gap-1">
              {tools.map((event) => {
                const name = dataString(event, "name") ?? dataString(event, "tool") ?? "—";
                const decision = dataString(event, "decision") ?? dataString(event, "kind") ?? "allow";
                return (
                  <li key={event.id} className="flex items-center justify-between gap-2 type-small">
                    <span className="min-w-0 truncate" title={toolLabel(name)}>
                      {toolLabel(name)}{" "}
                      <span className="mono type-caption text-subtle">{name}</span>
                    </span>
                    <DecisionBadge decision={decision} />
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        {approval ? (
          <div
            role="status"
            className="flex flex-col gap-2 rounded-md border border-warning/40 bg-warning-soft p-3"
          >
            <p className="flex items-center gap-2 type-small font-medium text-warning-fg">
              <ShieldAlert className="h-4 w-4" aria-hidden="true" />
              {t("sim.approvalPending")}
            </p>
            <div className="flex items-center justify-between gap-2">
              <span className="type-caption">
                {toolLabel(approval.tool)}{" "}
                <span className="mono text-subtle">{approval.tool}</span>
              </span>
              <RiskBadge risk={approval.risk} />
            </div>
            {approval.rule ? (
              <p className="type-caption text-subtle">
                {t("sim.approvalRule")}: {ruleLabel(approval.rule)}{" "}
                <span className="mono">{approval.rule}</span>
              </p>
            ) : null}
            <p className={`type-caption tabular ${countdownTone}`}>{countdownLabel}</p>
          </div>
        ) : null}

        <div className="flex flex-col gap-1">
          <span className="type-caption text-subtle">{t("sim.handoff")}</span>
          {handoff ? (
            <div className="flex flex-col gap-1 rounded-md border border-border bg-surface-2 p-2">
              <p className="flex items-center gap-2 type-small">
                <Ticket className="h-4 w-4 text-info" aria-hidden="true" />
                {dataString(handoff, "reason") ?? "handoff"}
              </p>
              {dataString(handoff, "ticket_id") ? (
                <p className="mono type-caption text-subtle">
                  {t("sim.handoffTicket", { id: dataString(handoff, "ticket_id") ?? "" })}
                </p>
              ) : null}
            </div>
          ) : (
            <p className="type-small text-muted">{t("sim.noHandoff")}</p>
          )}
        </div>

        {events.length === 0 ? <EmptyState title={t("sim.operatorEmpty")} /> : null}
      </div>
    </Card>
  );
}
