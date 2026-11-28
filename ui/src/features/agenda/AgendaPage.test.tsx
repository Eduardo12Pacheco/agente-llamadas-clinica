import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { jsonResponse, mockFetch, renderWithProviders, type FetchRoute } from "../../test-utils";
import { appointment, sessionRoute } from "../test-helpers";
import { AgendaPage } from "./AgendaPage";

function routes(list: () => Response | Promise<Response>): FetchRoute[] {
  return [
    sessionRoute(),
    { match: (url) => url.includes("/appointments"), response: list },
    { match: (url) => url.endsWith("/ready"), response: () => jsonResponse({ ready: true, db: true, llm: { ok: true, detail: "fake" }, stt: { ok: true, detail: "fake" }, tts: { ok: true, detail: "fake" }, vad: { ok: true, detail: "silero" }, sip: { ok: false, detail: "disabled" } }) },
  ];
}

describe("AgendaPage", () => {
  it("shows the week grid with the seeded appointment", async () => {
    mockFetch(routes(() => jsonResponse([appointment()])));
    renderWithProviders(<AgendaPage />, { route: "/agenda" });
    expect(await screen.findByRole("button", { name: /Abrir la cita/ })).toBeInTheDocument();
    expect(screen.getByText("Ana Torres")).toBeInTheDocument();
    expect(screen.getByText(/Profesional/)).toBeInTheDocument();
  });

  it("renders the empty state for a week without appointments", async () => {
    mockFetch(routes(() => jsonResponse([])));
    renderWithProviders(<AgendaPage />, { route: "/agenda" });
    expect(await screen.findByText("No hay citas en esta semana.")).toBeInTheDocument();
  });

  it("renders the error banner and retries", async () => {
    const user = userEvent.setup();
    let attempts = 0;
    mockFetch(
      routes(() => {
        attempts += 1;
        return attempts === 1 ? jsonResponse({ detail: "boom" }, 500) : jsonResponse([appointment()]);
      }),
    );
    renderWithProviders(<AgendaPage />, { route: "/agenda" });
    expect(await screen.findByText("No se pudo cargar la agenda.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("button", { name: /Abrir la cita/ })).toBeInTheDocument();
  });

  it("opens the appointment drawer with its details", async () => {
    const user = userEvent.setup();
    mockFetch(routes(() => jsonResponse([appointment({ created_by_call_id: "CALL-9" })])));
    renderWithProviders(<AgendaPage />, { route: "/agenda" });
    await user.click(await screen.findByRole("button", { name: /Abrir la cita/ }));
    expect(await screen.findByText("Detalle de la cita")).toBeInTheDocument();
    expect(screen.getByText("Limpieza dental")).toBeInTheDocument();
    expect(screen.getByText("CALL-9")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ver llamada" })).toBeInTheDocument();
  });

  it("shortens the call id in the drawer with a tooltip for the full value", async () => {
    const user = userEvent.setup();
    const callId = "123e4567-e89b-12d3-a456-426614174000";
    mockFetch(routes(() => jsonResponse([appointment({ created_by_call_id: callId })])));
    renderWithProviders(<AgendaPage />, { route: "/agenda" });
    await user.click(await screen.findByRole("button", { name: /Abrir la cita/ }));
    expect(await screen.findByText("123e4567")).toBeInTheDocument();
    expect(screen.getByTitle(callId)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: `Copiar el identificador ${callId}` })).toBeInTheDocument();
  });

  it("navigates to the next week with a new range", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(routes(() => jsonResponse([appointment()])));
    renderWithProviders(<AgendaPage />, { route: "/agenda" });
    await screen.findByRole("button", { name: /Abrir la cita/ });
    await user.click(screen.getByRole("button", { name: "Semana siguiente" }));
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([url]) => String(url).includes("from=2026-12-07")),
      ).toBe(true),
    );
  });

  it("filters by branch", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(routes(() => jsonResponse([appointment()])));
    renderWithProviders(<AgendaPage />, { route: "/agenda" });
    await screen.findByRole("button", { name: /Abrir la cita/ });
    await user.click(screen.getByLabelText("Sede"));
    await user.click(await screen.findByRole("option", { name: "Samborondón" }));
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([url]) => String(url).includes("branch=SAM"))).toBe(true),
    );
  });

  it("shows the legend for every appointment status", async () => {
    mockFetch(routes(() => jsonResponse([appointment()])));
    renderWithProviders(<AgendaPage />, { route: "/agenda" });
    await screen.findByRole("button", { name: /Abrir la cita/ });
    expect(screen.getByText("Programada")).toBeInTheDocument();
    expect(screen.getByText("Completada")).toBeInTheDocument();
    expect(screen.getByText("Cancelada")).toBeInTheDocument();
    expect(screen.getByText("No asistió")).toBeInTheDocument();
  });
});
