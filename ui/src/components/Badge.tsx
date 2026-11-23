import clsx from "clsx";
import { Lock } from "lucide-react";
import type { ReactNode } from "react";
import { t } from "../i18n/t";

type Tone = "success" | "warning" | "danger" | "info" | "accent" | "neutral";

const tones: Record<Tone, string> = {
  success: "bg-success-soft text-success-fg",
  warning: "bg-warning-soft text-warning-fg",
  danger: "bg-danger-soft text-danger-fg",
  info: "bg-info-soft text-info-fg",
  accent: "bg-accent-soft text-accent",
  neutral: "bg-surface-2 text-muted",
};

export function Badge({
  tone = "neutral",
  icon,
  children,
  title,
}: {
  tone?: Tone;
  icon?: ReactNode;
  children: ReactNode;
  title?: string;
}) {
  return (
    <span
      className={clsx(
        "inline-flex h-5 items-center gap-1 whitespace-nowrap rounded-pill px-2 type-caption",
        tones[tone],
      )}
      title={title}
    >
      {icon}
      {children}
    </span>
  );
}

export function RiskBadge({ risk }: { risk: string }) {
  const labels: Record<string, string> = {
    low: t("badges.riskLow"),
    medium: t("badges.riskMedium"),
    high: t("badges.riskHigh"),
    priority: t("badges.riskPriority"),
  };
  const tone: Tone =
    risk === "high" || risk === "priority" ? "danger" : risk === "medium" ? "warning" : "success";
  return <Badge tone={tone}>{labels[risk] ?? risk}</Badge>;
}

export function StatusBadge({ status }: { status: string }) {
  const labels: Record<string, string> = {
    bot: t("badges.statusBot"),
    human: t("badges.statusHuman"),
    pending_approval: t("badges.statusPendingApproval"),
    locked: t("badges.statusLocked"),
    closed: t("badges.statusClosed"),
    ended: t("badges.statusClosed"),
    active: t("badges.statusBot"),
  };
  const tone: Tone =
    status === "human"
      ? "info"
      : status === "pending_approval"
        ? "warning"
        : status === "locked"
          ? "danger"
          : status === "closed" || status === "ended"
            ? "neutral"
            : "accent";
  return <Badge tone={tone}>{labels[status] ?? status}</Badge>;
}

export function ClassificationBadge({ level }: { level: "P0" | "P1" | "P2" | "P3" | "P4" }) {
  const tone: Tone =
    level === "P0" ? "info" : level === "P1" || level === "P2" ? "warning" : "danger";
  return (
    <Badge tone={tone} icon={level === "P3" || level === "P4" ? <Lock className="h-3 w-3" aria-hidden="true" /> : undefined}>
      {level}
    </Badge>
  );
}

export function ChannelBadge({ channel }: { channel: string }) {
  const labels: Record<string, string> = {
    browser: t("badges.channelBrowser"),
    sip: t("badges.channelSip"),
    twilio: t("badges.channelTwilio"),
    mic: t("badges.channelMic"),
    wav: t("badges.channelWav"),
    text: t("badges.channelText"),
    scripted: t("badges.channelScripted"),
  };
  return <Badge tone="neutral">{labels[channel] ?? channel}</Badge>;
}

export function DecisionBadge({ decision }: { decision: string }) {
  const labels: Record<string, string> = {
    allow: t("badges.decisionAllow"),
    deny: t("badges.decisionDeny"),
    needs_approval: t("badges.decisionNeedsApproval"),
    needs_confirmation: t("badges.decisionNeedsConfirmation"),
    needs_identity: t("badges.decisionNeedsIdentity"),
  };
  const tone: Tone =
    decision === "deny" ? "danger" : decision === "allow" ? "success" : "warning";
  return <Badge tone={tone}>{labels[decision] ?? decision}</Badge>;
}
