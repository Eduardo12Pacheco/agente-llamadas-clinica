import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { Input } from "./Input";

describe("Input", () => {
  it("associates its label and description", () => {
    render(<Input label="Usuario" helper="Su cuenta local" />);
    const input = screen.getByLabelText("Usuario");
    expect(input).toHaveAccessibleDescription("Su cuenta local");
    expect(input.className).toContain("h-9");
  });

  it("announces errors and accepts typed text", async () => {
    const user = userEvent.setup();
    render(<Input label="Contraseña" error="Campo obligatorio" type="password" />);
    const input = screen.getByLabelText("Contraseña");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input).toHaveAccessibleDescription("Campo obligatorio");
    await user.type(input, "secret");
    expect(input).toHaveValue("secret");
  });
});
