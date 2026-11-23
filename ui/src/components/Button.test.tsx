import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { TooltipProvider } from "./Tooltip";
import { Button } from "./Button";

function computeWidth(element: HTMLElement): string {
  return getComputedStyle(element).width;
}

describe("Button", () => {
  it("renders the primary variant and fires onClick", async () => {
    const user = userEvent.setup();
    const onClick = vi.fn();
    render(
      <Button variant="primary" onClick={onClick}>
        Guardar
      </Button>,
    );
    const button = screen.getByRole("button", { name: "Guardar" });
    expect(button.className).toContain("bg-accent");
    await user.click(button);
    expect(onClick).toHaveBeenCalledOnce();
  });

  it("keeps the width and disables the button while loading", () => {
    render(<Button loading>Guardar</Button>);
    const button = screen.getByRole("button", { name: "Guardar" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
    expect(button.querySelector(".invisible")).not.toBeNull();
    expect(computeWidth(button)).not.toBe("");
  });

  it("renders icon-only buttons with a tooltip and accessible name", async () => {
    const user = userEvent.setup();
    render(
      <TooltipProvider>
        <Button iconOnly icon={<span aria-hidden="true">+</span>} aria-label="Nueva llamada" tooltip="Nueva llamada" />
      </TooltipProvider>,
    );
    const button = screen.getByRole("button", { name: "Nueva llamada" });
    expect(button.className).toContain("w-9");
    await user.tab();
    expect(await screen.findByRole("tooltip")).toHaveTextContent("Nueva llamada");
  });

  it("applies the three documented sizes", () => {
    const { rerender } = render(<Button size="sm">sm</Button>);
    expect(screen.getByRole("button").className).toContain("h-7");
    rerender(<Button size="md">md</Button>);
    expect(screen.getByRole("button").className).toContain("h-9");
    rerender(<Button size="lg">lg</Button>);
    expect(screen.getByRole("button").className).toContain("h-11");
  });
});
