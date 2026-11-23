import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { Tabs } from "./Tabs";

function Harness() {
  const [value, setValue] = useState("patient");
  return (
    <Tabs
      label="Contexto"
      value={value}
      onValueChange={setValue}
      items={[
        { value: "patient", label: "Paciente", content: <p>Datos del paciente</p> },
        { value: "agent", label: "Agente", content: <p>Datos del agente</p> },
      ]}
    />
  );
}

describe("Tabs", () => {
  it("switches panels with the keyboard", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const patient = screen.getByRole("tab", { name: "Paciente" });
    patient.focus();
    await user.keyboard("{ArrowRight}");
    expect(await screen.findByText("Datos del agente")).toBeInTheDocument();
  });
});
