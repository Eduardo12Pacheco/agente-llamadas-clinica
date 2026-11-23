import { render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { Dialog } from "./Dialog";
import { Button } from "./Button";

function Harness() {
  const [open, setOpen] = useState(true);
  return (
    <Dialog
      open={open}
      onOpenChange={setOpen}
      title="Rechazar solicitud"
      description="Indique el motivo"
      closeLabel="Cerrar"
      actions={<Button variant="secondary" onClick={() => setOpen(false)}>Cancelar</Button>}
    >
      <p>Campo de motivo</p>
    </Dialog>
  );
}

describe("Dialog", () => {
  it("renders the title, description and bottom-right actions", () => {
    render(<Harness />);
    expect(screen.getByRole("dialog", { name: "Rechazar solicitud" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancelar" })).toBeInTheDocument();
  });
});
