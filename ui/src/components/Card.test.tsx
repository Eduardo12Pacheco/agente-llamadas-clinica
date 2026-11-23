import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Card } from "./Card";
import { Button } from "./Button";

describe("Card", () => {
  it("renders a title and at most one header action", () => {
    render(
      <Card title="Resumen" action={<Button size="sm">Ver</Button>}>
        Contenido
      </Card>,
    );
    expect(screen.getByRole("heading", { name: "Resumen" })).toBeInTheDocument();
    const header = screen.getByRole("heading", { name: "Resumen" }).parentElement;
    expect(header?.querySelectorAll("button")).toHaveLength(1);
    expect(screen.getByText("Contenido")).toBeInTheDocument();
  });

  it("renders without a header", () => {
    render(<Card>solo cuerpo</Card>);
    expect(screen.queryByRole("heading")).toBeNull();
    expect(screen.getByText("solo cuerpo")).toBeInTheDocument();
  });
});
