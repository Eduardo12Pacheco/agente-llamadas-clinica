import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { CallTurn, DecisionStep } from "../../lib/api";
import { DecisionChips, systemEventsForDecisions } from "./DecisionChips";

const CHAIN = [
  { step: "guard", status: "ok", kinds: [] },
  { step: "intent", value: "book" },
  { step: "identity", status: "verified" },
  { step: "tool", tool: "book_appointment", status: "allow", executed: true },
  { step: "output", status: "ok" },
];

function turn(decisions: DecisionStep[]): CallTurn {
  return {
    idx: 3,
    role: "agent",
    source: "text",
    text: "Listo, su cita quedó agendada.",
    interrupted: false,
    confidence: null,
    started_ms: 1200,
    ended_ms: 3600,
    endpoint_ms: null,
    stt_ms: null,
    llm_first_token_ms: null,
    llm_total_ms: null,
    tts_first_chunk_ms: null,
    first_audio_ms: null,
    decisions,
    trace_id: null,
    trace_turn: null,
  };
}

function renderChips(decisions: DecisionStep[] = CHAIN) {
  return render(
    <MemoryRouter>
      <DecisionChips callId="CALL-1" turn={turn(decisions)} />
    </MemoryRouter>,
  );
}

describe("DecisionChips", () => {
  it("renders the five-step chain with Spanish labels and trace links", () => {
    renderChips();
    expect(screen.getByText("Guard de entrada ✓")).toBeInTheDocument();
    expect(screen.getByText("Intención: Agendar")).toBeInTheDocument();
    expect(screen.getByText("Identidad ✓")).toBeInTheDocument();
    expect(screen.getByText("Agendar cita · Permitida")).toBeInTheDocument();
    expect(screen.getByText("Guard de salida ✓")).toBeInTheDocument();
    const links = screen.getAllByRole("link");
    expect(links).toHaveLength(5);
    expect(links[3]).toHaveAttribute("href", "/trazas?call=CALL-1&turn=3");
    expect(links[3]).toHaveAttribute("title", expect.stringContaining("book_appointment"));
  });

  it("marks identity and approval requirements with warning/danger tones", () => {
    renderChips([
      { step: "guard", status: "alert", kinds: ["injection"] },
      { step: "intent", value: "appointments" },
      { step: "identity", status: "required" },
      { step: "tool", tool: "get_my_appointments", status: "needs_identity", executed: false },
      { step: "approval", status: "rejected" },
      { step: "output", status: "blocked" },
    ]);
    expect(screen.getByText("Guard de entrada · alerta")).toBeInTheDocument();
    expect(screen.getByText("Identidad pendiente")).toBeInTheDocument();
    expect(screen.getByText("Consultar citas · Requiere identidad")).toBeInTheDocument();
    expect(screen.getByText("Aprobación: rechazada")).toBeInTheDocument();
    expect(screen.getByText("Guard de salida · bloqueado")).toBeInTheDocument();
  });

  it("renders nothing without a chain", () => {
    renderChips([]);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});

describe("systemEventsForDecisions", () => {
  it("turns blocked tools and guards into centered system lines", () => {
    const events = systemEventsForDecisions([
      { step: "guard", status: "alert", kinds: ["injection"] },
      { step: "intent", value: "book" },
      { step: "identity", status: "required" },
      { step: "tool", tool: "book_appointment", status: "needs_identity", executed: false },
      { step: "output", status: "blocked" },
    ]);
    expect(events.map((event) => event.text)).toEqual([
      "Guard de entrada · alerta",
      "Identidad requerida · Agendar cita bloqueada",
      "Guard de salida · respuesta bloqueada",
    ]);
    expect(events[1]?.details).toContain("book_appointment");
    expect(events[1]?.details).toContain("requires_verified");
  });
});
