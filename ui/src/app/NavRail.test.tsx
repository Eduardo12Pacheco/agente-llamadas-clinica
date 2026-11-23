import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { renderWithProviders } from "../test-utils";
import { NavRail } from "./NavRail";

describe("NavRail", () => {
  it("links every screen and highlights the active route", async () => {
    renderWithProviders(<NavRail />, { route: "/llamadas" });
    const calls = await screen.findByRole("link", { name: "Llamadas" });
    expect(calls).toHaveAttribute("aria-current", "page");
    for (const name of ["Simulador", "Aprobaciones", "Agenda", "Auditoría", "Trazas", "Evaluación", "Ajustes"]) {
      expect(screen.getByRole("link", { name })).toBeInTheDocument();
    }
  });

  it("expands and persists the labels", async () => {
    const user = userEvent.setup();
    renderWithProviders(<NavRail />, { route: "/llamadas" });
    await user.click(screen.getByRole("button", { name: "Expandir navegación" }));
    expect(window.localStorage.getItem("clinic-nav-expanded")).toBe("true");
    expect(screen.getByRole("button", { name: "Contraer navegación" })).toBeInTheDocument();
  });
});
