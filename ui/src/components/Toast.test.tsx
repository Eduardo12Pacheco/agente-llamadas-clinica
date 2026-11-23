import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ToastProvider, useToast } from "./Toast";

function Trigger({ message }: { message: string }) {
  const { push } = useToast();
  return (
    <button type="button" onClick={() => push(message)}>
      Lanzar
    </button>
  );
}

describe("Toast", () => {
  it("stacks at most three toasts", async () => {
    const user = userEvent.setup();
    render(
      <ToastProvider closeLabel="Cerrar aviso">
        <Trigger message="Aviso" />
      </ToastProvider>,
    );
    for (let index = 0; index < 4; index += 1) {
      await user.click(screen.getByRole("button", { name: "Lanzar" }));
    }
    expect(screen.getAllByText("Aviso")).toHaveLength(3);
  });
});
