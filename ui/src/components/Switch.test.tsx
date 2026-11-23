import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { Switch } from "./Switch";

function Harness() {
  const [checked, setChecked] = useState(false);
  return <Switch label="Grabación" checked={checked} onCheckedChange={setChecked} />;
}

describe("Switch", () => {
  it("toggles with the accessible label", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const control = screen.getByRole("switch", { name: "Grabación" });
    expect(control).toHaveAttribute("aria-checked", "false");
    await user.click(control);
    expect(control).toHaveAttribute("aria-checked", "true");
  });
});
