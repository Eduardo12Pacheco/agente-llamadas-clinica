import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "../test-utils";
import { IdValue } from "./IdValue";

describe("IdValue", () => {
  it("shows the short id with a tooltip and copies the full value", async () => {
    const user = userEvent.setup();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    const value = "123e4567-e89b-12d3-a456-426614174000";
    renderWithProviders(<IdValue value={value} />);
    expect(screen.getByText("123e4567")).toHaveAttribute("title", value);
    await user.click(screen.getByRole("button", { name: `Copiar el identificador ${value}` }));
    expect(writeText).toHaveBeenCalledWith(value);
    expect(await screen.findByText("Identificador copiado.")).toBeInTheDocument();
  });
});
