import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Badge, ClassificationBadge, DecisionBadge, RiskBadge, StatusBadge } from "./Badge";

describe("Badge", () => {
  it("uses the soft semantic token and always carries text", () => {
    render(<Badge tone="success">Activa</Badge>);
    const badge = screen.getByText("Activa");
    expect(badge.className).toContain("bg-success-soft");
    expect(badge.className).toContain("text-success-fg");
  });

  it("maps risk levels to fixed meanings", () => {
    const { rerender } = render(<RiskBadge risk="low" />);
    expect(screen.getByText("Riesgo bajo").className).toContain("bg-success-soft");
    rerender(<RiskBadge risk="medium" />);
    expect(screen.getByText("Riesgo medio").className).toContain("bg-warning-soft");
    rerender(<RiskBadge risk="high" />);
    expect(screen.getByText("Riesgo alto").className).toContain("bg-danger-soft");
  });

  it("locks P3 and P4 classifications", () => {
    render(<ClassificationBadge level="P3" />);
    expect(screen.getByText("P3").closest("span")?.querySelector("svg")).not.toBeNull();
  });

  it("renders conversation statuses and policy decisions", () => {
    const { rerender } = render(<StatusBadge status="pending_approval" />);
    expect(screen.getByText("Aprobación")).toBeInTheDocument();
    rerender(<StatusBadge status="human" />);
    expect(screen.getByText("Humano")).toBeInTheDocument();
    rerender(<DecisionBadge decision="deny" />);
    expect(screen.getByText("Bloqueada")).toBeInTheDocument();
  });
});
