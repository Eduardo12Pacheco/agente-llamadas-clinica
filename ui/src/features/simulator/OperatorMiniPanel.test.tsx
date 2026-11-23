import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { CallEvent } from "../../lib/api";
import { TooltipProvider } from "../../components/Tooltip";
import { OperatorMiniPanel } from "./OperatorMiniPanel";

function event(id: number, type: string, data: Record<string, unknown>): CallEvent {
  return { id, ts: "2026-12-01T09:00:00-05:00", type, call_id: "call-1", data };
}

describe("OperatorMiniPanel", () => {
  it("shows an empty state without activity", () => {
    render(
      <TooltipProvider>
        <OperatorMiniPanel events={[]} />
      </TooltipProvider>,
    );
    expect(screen.getByText("Sin actividad todavía.")).toBeInTheDocument();
  });

  it("shows identity, tool decisions and the handoff ticket", () => {
    render(
      <TooltipProvider>
        <OperatorMiniPanel
          events={[
            event(1, "identity.state", { status: "verified", patient_id: "P0003" }),
            event(2, "policy.decision", { tool: "find_available_slots", kind: "allow" }),
            event(3, "policy.decision", { tool: "book_appointment", kind: "needs_confirmation" }),
            event(4, "handoff.created", { reason: "human_requested", ticket_id: "T0004" }),
          ]}
        />
      </TooltipProvider>,
    );
    expect(screen.getByText("Verificado")).toBeInTheDocument();
    expect(screen.getByText("find_available_slots")).toBeInTheDocument();
    expect(screen.getByText("Requiere confirmación")).toBeInTheDocument();
    expect(screen.getByText("human_requested")).toBeInTheDocument();
    expect(screen.getByText("Ticket T0004")).toBeInTheDocument();
  });

  it("shows a pending approval with its countdown", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-01T09:00:00-05:00"));
    try {
      render(
        <TooltipProvider>
          <OperatorMiniPanel
            events={[
              event(1, "approval.requested", {
                approval_id: "AP0001",
                tool: "cancel_appointment",
                risk: "high",
                rule_id: "cancel_under_24h",
              }),
            ]}
          />
        </TooltipProvider>,
      );
      expect(screen.getByText("Aprobación pendiente")).toBeInTheDocument();
      expect(screen.getByText("cancel_appointment")).toBeInTheDocument();
      expect(screen.getByText("Vence en 15:00")).toBeInTheDocument();
      expect(screen.getByText("Regla: cancel_under_24h")).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });
});
