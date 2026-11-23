import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Composer } from "./Composer";

describe("Composer", () => {
  it("sends with Enter and keeps multiline with Shift+Enter", async () => {
    const user = userEvent.setup();
    const onSend = vi.fn();
    render(<Composer onSend={onSend} />);
    const field = screen.getByRole("textbox");
    await user.type(field, "Hola");
    await user.keyboard("{Shift>}{Enter}{/Shift}");
    await user.type(field, "mundo");
    expect(onSend).not.toHaveBeenCalled();
    await user.keyboard("{Enter}");
    expect(onSend).toHaveBeenCalledWith("Hola\nmundo");
    expect(field).toHaveValue("");
  });

  it("disables the send button for blank input", () => {
    render(<Composer onSend={() => undefined} />);
    expect(screen.getByRole("button", { name: "Enviar mensaje" })).toBeDisabled();
  });
});
