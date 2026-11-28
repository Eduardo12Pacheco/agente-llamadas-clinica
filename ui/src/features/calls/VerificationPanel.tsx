import { Check, Circle, Lock, X } from "lucide-react";
import { Badge } from "../../components/Badge";
import { Card } from "../../components/Card";
import { t } from "../../i18n/t";
import type { CallIdentity } from "../../lib/api";
import { toolLabel } from "../../lib/labels";

const DEFAULT_IDENTITY: CallIdentity = {
  status: "anonymous",
  attempts_left: 3,
  cedula_requested: false,
  cedula_collected: false,
  cedula_match: null,
  blocked_tools: [],
};

type StepState = "done" | "pending" | "failed" | "locked";

function StepIcon({ state }: { state: StepState }) {
  if (state === "done") return <Check className="h-4 w-4 text-success" aria-hidden="true" />;
  if (state === "failed") return <X className="h-4 w-4 text-danger" aria-hidden="true" />;
  if (state === "locked") return <Lock className="h-4 w-4 text-danger" aria-hidden="true" />;
  return <Circle className="h-4 w-4 text-subtle" aria-hidden="true" />;
}

function stepLabel(state: StepState): string {
  if (state === "done") return t("calls.identityStepDone");
  if (state === "failed") return t("calls.identityStepFailed");
  if (state === "locked") return t("calls.identityStepLocked");
  return t("calls.identityStepPending");
}

function stepTone(state: StepState): "success" | "danger" | "neutral" {
  if (state === "done") return "success";
  if (state === "failed" || state === "locked") return "danger";
  return "neutral";
}

function Step({ label, state }: { label: string; state: StepState }) {
  return (
    <li className="flex items-center justify-between gap-2">
      <span className="flex min-w-0 items-center gap-2 type-small">
        <StepIcon state={state} />
        <span className="truncate">{label}</span>
      </span>
      <Badge tone={stepTone(state)}>{stepLabel(state)}</Badge>
    </li>
  );
}

export function VerificationPanel({ identity }: { identity?: CallIdentity }) {
  const data = identity ?? DEFAULT_IDENTITY;
  const locked = data.status === "locked";
  const matchState: StepState =
    data.cedula_match === true
      ? "done"
      : data.cedula_match === false || locked
        ? locked
          ? "locked"
          : "failed"
        : "pending";
  const readState: StepState = data.cedula_collected ? "done" : "pending";
  const requestedState: StepState = data.cedula_requested ? "done" : "pending";
  return (
    <div className="flex flex-col gap-4">
      <Card title={t("calls.identityPanelTitle")}>
        <div className="flex flex-col gap-3">
          <ol className="flex flex-col gap-2">
            <Step label={t("calls.identityStepCedulaRequested")} state={requestedState} />
            <Step label={t("calls.identityStepCedulaRead")} state={readState} />
            <Step label={t("calls.identityStepMatch")} state={matchState} />
          </ol>
          <p className="type-caption tabular text-subtle">
            {t("calls.identityAttempts", { left: data.attempts_left })}
          </p>
        </div>
      </Card>
      <Card title={t("calls.identityBlocked")}>
        {data.blocked_tools.length === 0 ? (
          <p className="type-small text-muted">{t("calls.identityBlockedEmpty")}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {data.blocked_tools.map((blocked) => (
              <li key={blocked.tool} className="flex items-start justify-between gap-2">
                <span className="flex min-w-0 flex-col gap-0.5">
                  <span className="type-small">{toolLabel(blocked.tool)}</span>
                  <span className="mono truncate type-caption text-subtle" title={blocked.tool}>
                    {blocked.tool} · {t("calls.identityReasonRequiresIdentity")}
                  </span>
                </span>
                {blocked.attempted ? <Badge tone="warning">{t("calls.identityAttempted")}</Badge> : null}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
