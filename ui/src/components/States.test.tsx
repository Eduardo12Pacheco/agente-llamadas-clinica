import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { EmptyState, ErrorBanner, OfflineBanner, Skeleton } from "./States";

describe("States", () => {
  it("renders skeleton placeholders as busy", () => {
    render(<Skeleton rows={2} />);
    expect(document.querySelector("[aria-busy='true']")).not.toBeNull();
    expect(document.querySelectorAll('[class*="animate-pulse"]')).toHaveLength(2);
  });

  it("renders an empty state with an action", () => {
    render(<EmptyState title="No hay llamadas" description="Abra el simulador" action={<button type="button">Abrir</button>} />);
    expect(screen.getByText("No hay llamadas")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Abrir" })).toBeInTheDocument();
  });

  it("retries from the error banner", async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();
    render(<ErrorBanner message="Falló" retryLabel="Reintentar" onRetry={onRetry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Falló");
    await user.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("links the offline banner to settings", () => {
    render(<OfflineBanner message="Modelo no disponible" linkLabel="Abrir Ajustes" />);
    expect(screen.getByRole("status")).toHaveTextContent("Modelo no disponible");
    expect(screen.getByRole("link", { name: "Abrir Ajustes" })).toHaveAttribute("href", "/ajustes");
  });
});
