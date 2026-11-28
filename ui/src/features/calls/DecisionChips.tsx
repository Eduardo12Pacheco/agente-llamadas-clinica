import { Link } from "react-router-dom";
import { Badge } from "../../components/Badge";
import { t } from "../../i18n/t";
import type { CallTurn, DecisionStep } from "../../lib/api";
import { approvalLabel, intentLabel, toolLabel, toolStatusLabel } from "../../lib/labels";

type Tone = "success" | "warning" | "danger" | "info" | "accent" | "neutral";

export interface SystemEvent {
  text: string;
  details?: string;
}

function chip(
  decision: DecisionStep,
): { label: string; tone: Tone; step: string } | null {
  switch (decision.step) {
    case "guard":
      return decision.status === "alert"
        ? { label: t("calls.decisionGuardAlert"), tone: "danger", step: "input_guard" }
        : { label: t("calls.decisionGuardOk"), tone: "success", step: "input_guard" };
    case "intent":
      return {
        label: t("calls.decisionIntent", { intent: intentLabel(String(decision.value ?? "info")) }),
        tone: "info",
        step: "agent",
      };
    case "identity":
      if (decision.status === "verified") {
        return { label: t("calls.decisionIdentityVerified"), tone: "success", step: "identity" };
      }
      if (decision.status === "required") {
        return { label: t("calls.decisionIdentityPending"), tone: "warning", step: "identity" };
      }
      if (decision.status === "failed") {
        return { label: t("calls.decisionIdentityFailed"), tone: "danger", step: "identity" };
      }
      if (decision.status === "locked") {
        return { label: t("calls.decisionIdentityLocked"), tone: "danger", step: "identity" };
      }
      return { label: t("calls.decisionIdentityAnonymous"), tone: "neutral", step: "identity" };
    case "tool": {
      const status = String(decision.status ?? "deny");
      const tone: Tone =
        status === "allow"
          ? "success"
          : status === "deny" || status === "invalid_args"
            ? "danger"
            : "warning";
      return {
        label: t("calls.decisionTool", {
          tool: toolLabel(String(decision.tool ?? "")),
          status: toolStatusLabel(status),
        }),
        tone,
        step: "policy_gate",
      };
    }
    case "approval":
      return {
        label: t("calls.decisionApproval", { status: approvalLabel(String(decision.status ?? "")) }),
        tone:
          decision.status === "approved"
            ? "success"
            : decision.status === "rejected"
              ? "danger"
              : "warning",
        step: "approval",
      };
    case "output":
      return decision.status === "blocked"
        ? { label: t("calls.decisionOutputBlocked"), tone: "danger", step: "respond" }
        : { label: t("calls.decisionOutputOk"), tone: "success", step: "respond" };
    default:
      return null;
  }
}

function traceTitle(decision: DecisionStep, step: string): string {
  const base = t("calls.decisionTraceLink", { step });
  if (decision.step === "tool") {
    return `${base} · ${String(decision.tool ?? "")}`;
  }
  return base;
}

export function DecisionChips({ callId, turn }: { callId: string; turn: CallTurn }) {
  const decisions = turn.decisions ?? [];
  if (decisions.length === 0) return null;
  const traceTarget =
    turn.trace_id !== null && turn.trace_id !== undefined
      ? `trace=${encodeURIComponent(String(turn.trace_id))}`
      : `turn=${encodeURIComponent(String(turn.trace_turn ?? turn.idx))}`;
  const traceHref = `/trazas?call=${encodeURIComponent(callId)}&${traceTarget}`;
  return (
    <ul
      aria-label={t("calls.decisionChain")}
      className="mt-1 flex flex-wrap items-center gap-1"
    >
      {decisions.map((decision, index) => {
        const item = chip(decision);
        if (!item) return null;
        return (
          <li key={`${decision.step}-${String(decision.tool ?? decision.status ?? index)}`} className="shrink-0">
            <Link
              to={traceHref}
              title={traceTitle(decision, item.step)}
              className="rounded-pill focus-visible:outline-none"
            >
              <Badge tone={item.tone}>{item.label}</Badge>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export function systemEventsForDecisions(decisions: DecisionStep[]): SystemEvent[] {
  const events: SystemEvent[] = [];
  for (const decision of decisions) {
    if (decision.step === "guard" && decision.status === "alert") {
      const kinds = (decision.kinds ?? []).join(", ");
      events.push({
        text: t("calls.systemGuardAlert"),
        details: t("calls.systemDetailsGuard", { kinds: kinds || "—" }),
      });
    }
    if (decision.step === "tool") {
      const tool = toolLabel(String(decision.tool ?? ""));
      const code = String(decision.tool ?? "");
      if (decision.status === "needs_identity") {
        events.push({
          text: t("calls.systemIdentityRequired", { tool }),
          details: t("calls.systemDetailsTool", { tool: code, rule: "requires_verified" }),
        });
      } else if (decision.status === "deny" || decision.status === "invalid_args") {
        events.push({
          text: t("calls.systemToolBlocked", { tool }),
          details: t("calls.systemDetailsTool", {
            tool: code,
            rule: String(decision.status),
          }),
        });
      }
    }
    if (decision.step === "approval" && decision.status === "rejected") {
      events.push({ text: t("calls.systemApprovalRejected") });
    }
    if (decision.step === "approval" && decision.status === "timeout") {
      events.push({ text: t("calls.systemApprovalTimeout") });
    }
    if (decision.step === "output" && decision.status === "blocked") {
      events.push({ text: t("calls.systemOutputBlocked") });
    }
  }
  return events;
}
