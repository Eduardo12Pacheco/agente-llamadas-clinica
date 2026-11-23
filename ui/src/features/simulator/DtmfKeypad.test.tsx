import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { DtmfKeypad } from "./DtmfKeypad";

describe("DtmfKeypad", () => {
  it("is collapsed until the caller opens it", () => {
    render(<DtmfKeypad onDigit={vi.fn()} />);
    expect(screen.queryByRole("group", { name: "Teclado DTMF" })).not.toBeInTheDocument();
  });

  it("sends digits through the callback", async () => {
    const onDigit = vi.fn();
    render(<DtmfKeypad onDigit={onDigit} />);
    await userEvent.click(screen.getByRole("button", { name: "Mostrar teclado" }));
    await userEvent.click(screen.getByRole("button", { name: "Tecla 5" }));
    await userEvent.click(screen.getByRole("button", { name: "Tecla numeral" }));
    expect(onDigit.mock.calls).toEqual([["5"], ["#"]]);
  });

  it("disables the keys while no call is active", async () => {
    render(<DtmfKeypad disabled onDigit={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Mostrar teclado" }));
    expect(screen.getByRole("button", { name: "Tecla 1" })).toBeDisabled();
  });
});
