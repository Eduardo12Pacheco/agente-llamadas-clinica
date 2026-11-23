import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { Textarea } from "./Textarea";

describe("Textarea", () => {
  it("associates the label and error", () => {
    render(<Textarea label="Motivo" error="Escriba un motivo" />);
    const field = screen.getByLabelText("Motivo");
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAccessibleDescription("Escriba un motivo");
  });

  it("types multiple lines", async () => {
    const user = userEvent.setup();
    render(<Textarea label="Nota" />);
    const field = screen.getByLabelText("Nota");
    await user.type(field, "línea uno{enter}línea dos");
    expect(field).toHaveValue("línea uno\nlínea dos");
  });
});
