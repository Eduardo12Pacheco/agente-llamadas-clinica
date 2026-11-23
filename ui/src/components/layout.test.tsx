import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Avatar } from "./Avatar";
import { LiveDot } from "./LiveDot";
import { Logo } from "./Logo";
import { PageHeader } from "./PageHeader";
import { ScrollPane } from "./ScrollPane";
import { StatCard } from "./StatCard";

describe("layout primitives", () => {
  it("shows initials or a phone placeholder in the avatar", () => {
    const { rerender } = render(<Avatar name="Valeria Mendoza" />);
    expect(screen.getByText("VM")).toBeInTheDocument();
    rerender(<Avatar name={null} />);
    expect(document.querySelector("svg")).not.toBeNull();
  });

  it("labels the live dot for screen readers", () => {
    render(<LiveDot label="En vivo" />);
    expect(screen.getByRole("img", { name: "En vivo" })).toBeInTheDocument();
  });

  it("renders an accessible logo and page header", () => {
    render(
      <>
        <Logo />
        <PageHeader title="Llamadas" subtitle="Recepción" actions={<button type="button">Acción</button>} />
      </>,
    );
    expect(screen.getByRole("img", { name: "Ceibo Dental" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Llamadas" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Acción" })).toBeInTheDocument();
  });

  it("renders a stat card and a scroll pane", () => {
    render(
      <ScrollPane>
        <StatCard label="Tasa de éxito" value="100 %" hint="12 escenarios" />
      </ScrollPane>,
    );
    expect(screen.getByText("Tasa de éxito")).toBeInTheDocument();
    expect(screen.getByText("100 %")).toBeInTheDocument();
  });
});
