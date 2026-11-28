import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CallIdentity } from "../../lib/api";
import { VerificationPanel } from "./VerificationPanel";

function identity(overrides: Partial<CallIdentity> = {}): CallIdentity {
  return {
    status: "anonymous",
    attempts_left: 3,
    cedula_requested: true,
    cedula_collected: false,
    cedula_match: null,
    blocked_tools: [
      { tool: "get_my_appointments", reason: "requires_identity", attempted: true },
      { tool: "book_appointment", reason: "requires_identity", attempted: false },
    ],
    ...overrides,
  };
}

describe("VerificationPanel", () => {
  it("shows the three verification steps, attempts left and blocked tools", () => {
    render(<VerificationPanel identity={identity()} />);
    expect(screen.getByText("Verificación de identidad")).toBeInTheDocument();
    expect(screen.getByText("Cédula solicitada")).toBeInTheDocument();
    expect(screen.getByText("Cédula leída")).toBeInTheDocument();
    expect(screen.getByText("Datos coinciden")).toBeInTheDocument();
    expect(screen.getByText("Intentos restantes: 3 de 3")).toBeInTheDocument();
    expect(screen.getByText("Agendar cita")).toBeInTheDocument();
    expect(screen.getByText("Consultar citas")).toBeInTheDocument();
    expect(screen.getAllByText(/requiere identidad/)).toHaveLength(2);
    expect(screen.getByText("Se intentó")).toBeInTheDocument();
  });

  it("lists every identity-gated tool from the policy catalog", () => {
    render(
      <VerificationPanel
        identity={identity({
          blocked_tools: [
            { tool: "get_my_appointments", reason: "requires_identity", attempted: false },
            { tool: "book_appointment", reason: "requires_identity", attempted: false },
            { tool: "reschedule_appointment", reason: "requires_identity", attempted: false },
            { tool: "cancel_appointment", reason: "requires_identity", attempted: false },
          ],
        })}
      />,
    );
    for (const label of ["Consultar citas", "Agendar cita", "Reprogramar cita", "Cancelar cita"]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
    expect(screen.queryByText("Ninguna herramienta bloqueada.")).not.toBeInTheDocument();
  });

  it("marks a failed match and the reduced attempt count", () => {
    render(
      <VerificationPanel
        identity={identity({
          status: "collecting_cedula",
          attempts_left: 2,
          cedula_collected: true,
          cedula_match: false,
        })}
      />,
    );
    expect(screen.getByText("No coincide")).toBeInTheDocument();
    expect(screen.getByText("Intentos restantes: 2 de 3")).toBeInTheDocument();
  });

  it("marks a locked verification", () => {
    render(
      <VerificationPanel
        identity={identity({
          status: "locked",
          attempts_left: 0,
          cedula_collected: true,
          cedula_match: false,
          blocked_tools: [],
        })}
      />,
    );
    expect(screen.getByText("Bloqueado")).toBeInTheDocument();
    expect(screen.getByText("Intentos restantes: 0 de 3")).toBeInTheDocument();
    expect(screen.getByText("Ninguna herramienta bloqueada.")).toBeInTheDocument();
  });
});
