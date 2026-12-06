import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  installFakeEventSource,
  jsonResponse,
  mockFetch,
  renderWithProviders,
  type FetchRoute,
} from "../../test-utils";
import { approval, sessionRoute } from "../test-helpers";
import { ApprovalsPage } from "./ApprovalsPage";

function routes(list: () => Response | Promise<Response>, post?: FetchRoute): FetchRoute[] {
  return [
    sessionRoute(),
    { match: (url) => url.includes("/approvals?status=pending"), response: list },
    post ?? {
      match: (url, init) => url.includes("/approvals/") && init?.method === "POST",
      response: () => jsonResponse(approval({ status: "approved" })),
    },
  ];
}

describe("ApprovalsPage", () => {
  beforeEach(() => {
    installFakeEventSource();
  });

  it("shows a skeleton and then the empty state", async () => {
    let release: (response: Response) => void = () => undefined;
    const pending = new Promise<Response>((resolve) => {
      release = resolve;
    });
    mockFetch(routes(() => pending));
    renderWithProviders(<ApprovalsPage />, { route: "/aprobaciones" });
    expect(document.querySelector("[aria-busy='true']")).not.toBeNull();
    release(jsonResponse([]));
    expect(await screen.findByText("No hay aprobaciones pendientes.")).toBeInTheDocument();
  });

  it("renders the error banner and retries", async () => {
    const user = userEvent.setup();
    let attempts = 0;
    const fetchMock = mockFetch(
      routes(() => {
        attempts += 1;
        return attempts === 1 ? jsonResponse({ detail: "boom" }, 500) : jsonResponse([approval()]);
      }),
    );
    renderWithProviders(<ApprovalsPage />, { route: "/aprobaciones" });
    expect(await screen.findByText("No se pudieron cargar las aprobaciones.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText(/Cancelar cita del 2 dic/)).toBeInTheDocument();
    const calls = fetchMock.mock.calls.filter(([url]) => String(url).includes("/approvals?"));
    expect(calls.length).toBeGreaterThanOrEqual(2);
  });

  it("uses the human action as the title and the agent utterance in a quote", async () => {
    const user = userEvent.setup();
    mockFetch(routes(() => jsonResponse([approval()])));
    renderWithProviders(<ApprovalsPage />, { route: "/aprobaciones" });
    expect(
      await screen.findByText("Cancelar cita del 2 dic 08:00 — Limpieza dental — Dra. Valeria Mendoza"),
    ).toBeInTheDocument();
    expect(screen.getByText("Cancelación con menos de 24 horas")).toBeInTheDocument();
    const quote = screen.getByText("Lo que dijo el agente");
    await user.click(quote);
    expect(screen.getByText(/Voy a cancelar su cita de limpieza dental/)).toBeVisible();
  });

  it("shows the approval details, rule and patient", async () => {
    mockFetch(routes(() => jsonResponse([approval()])));
    renderWithProviders(<ApprovalsPage />, { route: "/aprobaciones" });
    expect(await screen.findByText(/Ana Torres/)).toBeInTheDocument();
    expect(screen.getByText("Cancelar cita")).toBeInTheDocument();
    expect(screen.getByText("cancel_appointment")).toBeInTheDocument();
    expect(screen.getByText(/cancel_lt_24h/)).toBeInTheDocument();
    expect(screen.getByText("Llamada en curso")).toBeInTheDocument();
    expect(screen.getByText("Riesgo alto")).toBeInTheDocument();
  });

  it("counts down from the server countdown, not the browser clock", async () => {
    // The demo API runs on a fixed demo clock; the browser clock can be days ahead of it.
    vi.spyOn(Date, "now").mockReturnValue(new Date("2026-12-09T10:00:00-05:00").getTime());
    mockFetch(routes(() => jsonResponse([approval({ countdown_s: 600 })])));
    renderWithProviders(<ApprovalsPage />, { route: "/aprobaciones" });
    expect(await screen.findByTestId("approval-countdown")).toHaveTextContent("10:00");
    expect(screen.getByRole("button", { name: "Aprobar" })).toBeEnabled();
  });

  it("approves through the API", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(routes(() => jsonResponse([approval()])));
    renderWithProviders(<ApprovalsPage />, { route: "/aprobaciones" });
    await user.click(await screen.findByRole("button", { name: "Aprobar" }));
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          ([url, init]) =>
            String(url).includes("/approvals/AP0001/decision") && init?.method === "POST",
        ),
      ).toBe(true),
    );
    const call = fetchMock.mock.calls.find(
      ([url, init]) => String(url).includes("/approvals/AP0001/decision") && init?.method === "POST",
    );
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ decision: "approve" });
  });

  it("requires a reason before rejecting and then sends it", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(routes(() => jsonResponse([approval()])));
    renderWithProviders(<ApprovalsPage />, { route: "/aprobaciones" });
    await user.click(await screen.findByRole("button", { name: "Rechazar" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Rechazar solicitud" }));
    expect(screen.getByText("El motivo es obligatorio.")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Motivo del rechazo"), "Paciente no disponible");
    await user.click(screen.getByRole("button", { name: "Rechazar solicitud" }));
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([url]) => String(url).includes("/decisions") === false)).toBe(
        true,
      ),
    );
    const call = await waitFor(() => {
      const found = fetchMock.mock.calls.find(
        ([url, init]) =>
          String(url).includes("/approvals/AP0001/decision") && init?.method === "POST",
      );
      expect(found).toBeTruthy();
      return found;
    });
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({
      decision: "reject",
      reason: "Paciente no disponible",
    });
  });

  it("disables approve when the approval already expired", async () => {
    mockFetch(routes(() => jsonResponse([approval({ expires_at: "2020-01-01T00:00:00-05:00", countdown_s: 0 })])));
    renderWithProviders(<ApprovalsPage />, { route: "/aprobaciones" });
    const approve = await screen.findByRole("button", { name: "Aprobar" });
    expect(approve).toBeDisabled();
    expect(screen.getByText("Vencida")).toBeInTheDocument();
  });

  it.each([
    [14 * 60 * 1000 + 30_000, "14:30", "text-danger-fg"],
    [30 * 60 * 1000, "30:00", "text-warning-fg"],
    [2 * 60 * 60 * 1000 + 15 * 60 * 1000, "2 h 15 min", null],
    [30 * 60 * 60 * 1000, "1 d 6 h", null],
    [8 * 24 * 60 * 60 * 1000 + 6 * 60 * 60 * 1000, "8 d 6 h", null],
  ])("formats the approval countdown for %i ms", async (remaining, expected, toneClass) => {
    const now = new Date("2026-12-01T14:00:00-05:00").getTime();
    vi.spyOn(Date, "now").mockReturnValue(now);
    mockFetch(
      routes(() =>
        jsonResponse([
          approval({
            expires_at: new Date(now + remaining).toISOString(),
            countdown_s: remaining / 1000,
          }),
        ]),
      ),
    );
    renderWithProviders(<ApprovalsPage />, { route: "/aprobaciones" });
    const countdown = await screen.findByTestId("approval-countdown");
    expect(countdown).toHaveTextContent(expected);
    expect(screen.queryByText(/Vence en \d{4,}:/)).not.toBeInTheDocument();
    if (toneClass) expect(countdown).toHaveClass(toneClass);
  });

  it("refreshes the queue when an SSE approval event arrives", async () => {
    const FakeEventSource = installFakeEventSource();
    let calls = 0;
    mockFetch(
      routes(() => {
        calls += 1;
        return jsonResponse(calls > 1 ? [approval()] : []);
      }),
    );
    renderWithProviders(<ApprovalsPage />, { route: "/aprobaciones" });
    expect(await screen.findByText("No hay aprobaciones pendientes.")).toBeInTheDocument();
    await waitFor(() => expect(FakeEventSource.instances.length).toBeGreaterThan(0));
    FakeEventSource.instances[0]?.emit("approval.requested", {
      id: 1,
      ts: "2026-12-01T14:00:00Z",
      type: "approval.requested",
      call_id: "CALL-1",
      data: { approval_id: "AP0001" },
    });
    expect(await screen.findByText(/Cancelar cita del 2 dic/)).toBeInTheDocument();
  });
});
