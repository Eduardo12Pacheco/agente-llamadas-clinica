import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { jsonResponse, mockFetch, renderWithProviders } from "../test-utils";
import { approval } from "../features/test-helpers";
import { NavRail } from "./NavRail";

describe("NavRail", () => {
  it("links every screen and highlights the active route", async () => {
    renderWithProviders(<NavRail />, { route: "/llamadas" });
    const nav = screen.getByRole("navigation", { name: "Navegación principal" });
    expect(nav).toBeInTheDocument();
    const calls = await screen.findByRole("link", { name: "Llamadas" });
    expect(calls).toHaveAttribute("aria-current", "page");
    expect(calls).toHaveClass("h-11");
    expect(calls.querySelector('[data-testid="nav-icon-area"]')).toHaveClass("bg-accent-soft");
    expect(calls.querySelector('[data-testid="nav-active-bar"]')).toHaveClass(
      "h-5",
      "w-[3px]",
      "left-0",
    );
    expect(nav).toHaveClass("w-16");
    for (const name of ["Simulador", "Aprobaciones", "Agenda", "Auditoría", "Trazas", "Evaluación", "Ajustes"]) {
      expect(screen.getByRole("link", { name })).toBeInTheDocument();
    }
  });

  it("pins the pending approvals count inside the rail icon", async () => {
    mockFetch([
      {
        match: (url: string) => url.includes("/approvals?status=pending"),
        response: () => jsonResponse([approval()]),
      },
    ]);
    renderWithProviders(<NavRail />, { route: "/llamadas" });
    const badge = await screen.findByTestId("nav-approval-badge");
    expect(badge).toHaveTextContent("1");
    expect(badge).toHaveClass("absolute");
    expect(badge).toHaveClass("h-4");
    expect(badge.closest("a")).toHaveAttribute("href", "/aprobaciones");
    expect(badge.closest("nav")).toHaveAttribute("aria-label", "Navegación principal");
  });

  it("expands and persists the labels", async () => {
    const user = userEvent.setup();
    renderWithProviders(<NavRail />, { route: "/llamadas" });
    await user.click(screen.getByRole("button", { name: "Expandir menú" }));
    expect(window.localStorage.getItem("clinic-nav-expanded")).toBe("true");
    expect(screen.getByRole("button", { name: "Contraer menú" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Navegación principal" })).toHaveClass("w-[220px]");
  });
});
