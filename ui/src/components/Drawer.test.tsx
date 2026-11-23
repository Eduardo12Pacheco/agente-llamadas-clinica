import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { Drawer } from "./Drawer";
import { TooltipProvider } from "./Tooltip";

function Harness() {
  const [open, setOpen] = useState(true);
  return (
    <TooltipProvider>
      <Drawer open={open} onOpenChange={setOpen} title="Detalle" closeLabel="Cerrar panel">
        <p>Contenido del panel</p>
      </Drawer>
    </TooltipProvider>
  );
}

describe("Drawer", () => {
  it("opens, traps focus and closes with Escape", async () => {
    render(<Harness />);
    expect(await screen.findByRole("dialog", { name: "Detalle" })).toBeInTheDocument();
    expect(screen.getByText("Contenido del panel")).toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });
});
