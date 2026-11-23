import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Select } from "./Select";

const options = [
  { value: "URD", label: "Urdesa" },
  { value: "SAM", label: "Samborondón" },
];

describe("Select", () => {
  it("shows the current option with its label", () => {
    render(<Select label="Sede" value="URD" onValueChange={() => undefined} options={options} />);
    expect(screen.getByLabelText("Sede")).toHaveTextContent("Urdesa");
  });

  it("selects an option with the keyboard", async () => {
    const user = userEvent.setup();
    const onValueChange = vi.fn();
    render(
      <Select label="Sede" value="URD" onValueChange={onValueChange} options={options} />,
    );
    await user.click(screen.getByLabelText("Sede"));
    await user.click(await screen.findByRole("option", { name: "Samborondón" }));
    expect(onValueChange).toHaveBeenCalledWith("SAM");
  });
});
