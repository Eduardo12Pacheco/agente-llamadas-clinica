import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { jsonResponse, mockFetch, renderWithProviders, type FetchRoute } from "../../test-utils";
import { auditRow, sessionRoute } from "../test-helpers";
import { AuditPage } from "./AuditPage";

function routes(list: () => Response | Promise<Response>, verify?: FetchRoute): FetchRoute[] {
  return [
    sessionRoute(),
    { match: (url) => url.includes("/audit/verify"), response: verify?.response ?? (() => jsonResponse({ ok: true, count: 3, first_bad_seq: null })) },
    { match: (url) => url.includes("/audit?"), response: list },
  ];
}

describe("AuditPage", () => {
  it("shows a skeleton and then the empty state", async () => {
    let release: (response: Response) => void = () => undefined;
    const pending = new Promise<Response>((resolve) => {
      release = resolve;
    });
    mockFetch(routes(() => pending));
    renderWithProviders(<AuditPage />, { route: "/auditoria" });
    expect(document.querySelector("[aria-busy='true']")).not.toBeNull();
    release(jsonResponse([]));
    expect(await screen.findByText("No hay eventos de auditoría.")).toBeInTheDocument();
  });

  it("shows the error banner and retries", async () => {
    const user = userEvent.setup();
    let attempts = 0;
    mockFetch(
      routes(() => {
        attempts += 1;
        return attempts === 1 ? jsonResponse({ detail: "boom" }, 500) : jsonResponse([auditRow(1)]);
      }),
    );
    renderWithProviders(<AuditPage />, { route: "/auditoria" });
    expect(await screen.findByText("No se pudieron cargar los eventos.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText("abcdef123456")).toBeInTheDocument();
  });

  it("shows an intact chain and human-labelled audit rows", async () => {
    mockFetch(
      routes(() =>
        jsonResponse([
          auditRow(1, { call_id: "123e4567-e89b-12d3-a456-426614174000" }),
          auditRow(2, { actor: "clinician" }),
        ]),
      ),
    );
    renderWithProviders(<AuditPage />, { route: "/auditoria" });
    expect((await screen.findAllByText("Cadena íntegra · 3 eventos")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Identidad verificada").length).toBeGreaterThan(0);
    expect(screen.getAllByText("identity.verified").length).toBeGreaterThan(0);
    expect(screen.getByText("123e4567")).toBeInTheDocument();
    expect(screen.getByTitle("123e4567-e89b-12d3-a456-426614174000")).toBeInTheDocument();
    expect(screen.getByText("clinician")).toBeInTheDocument();
  });

  it("shows the danger state when the chain is broken", async () => {
    mockFetch(
      routes(
        () => jsonResponse([]),
        { match: (url) => url.includes("/audit/verify"), response: () => jsonResponse({ ok: false, count: 5, first_bad_seq: 4 }) },
      ),
    );
    renderWithProviders(<AuditPage />, { route: "/auditoria" });
    expect((await screen.findAllByText(/Cadena alterada en el evento #4/)).length).toBeGreaterThan(0);
  });

  it("verifies the chain again on demand", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(routes(() => jsonResponse([auditRow(1)])));
    renderWithProviders(<AuditPage />, { route: "/auditoria" });
    await screen.findAllByText("Cadena íntegra · 3 eventos");
    const before = fetchMock.mock.calls.filter(([url]) => String(url).includes("/audit/verify")).length;
    await user.click(screen.getByRole("button", { name: "Verificar de nuevo" }));
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.filter(([url]) => String(url).includes("/audit/verify")).length,
      ).toBeGreaterThan(before),
    );
  });

  it("filters by event and actor", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(routes(() => jsonResponse([auditRow(1)])));
    renderWithProviders(<AuditPage />, { route: "/auditoria" });
    await screen.findByText("abcdef123456");
    await user.click(screen.getByLabelText("Evento"));
    await user.click(await screen.findByRole("option", { name: /policy\.blocked_output/ }));
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([url]) => String(url).includes("event=policy.blocked_output")),
      ).toBe(true),
    );
    await user.type(screen.getByLabelText("Actor"), "ana");
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([url]) => String(url).includes("actor=ana"))).toBe(true),
    );
  });

  it("opens the payload drawer and links the CSV export", async () => {
    const user = userEvent.setup();
    mockFetch(routes(() => jsonResponse([auditRow(7, { payload: { patient_id: "P0001" } })])));
    renderWithProviders(<AuditPage />, { route: "/auditoria" });
    const exportLink = screen.getByRole("link", { name: "Exportar CSV" });
    expect(exportLink).toHaveAttribute("href", "/api/v1/audit/export.csv");
    await user.click(await screen.findByText("abcdef123456"));
    expect(await screen.findByText(/P0001/)).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("opens the selected row drawer with the keyboard", async () => {
    const user = userEvent.setup();
    mockFetch(
      routes(() =>
        jsonResponse([auditRow(1, { actor: "actor-1" }), auditRow(2, { actor: "actor-2" })]),
      ),
    );
    renderWithProviders(<AuditPage />, { route: "/auditoria" });
    await screen.findByText("actor-1");
    await user.keyboard("j");
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });

  it("virtualizes rows beyond the visible window", async () => {
    const rows = Array.from({ length: 100 }, (_, index) =>
      auditRow(index + 1, { actor: `actor-${index + 1}` }),
    );
    mockFetch(routes(() => jsonResponse(rows)));
    renderWithProviders(<AuditPage />, { route: "/auditoria" });
    await screen.findByText("actor-1");
    expect(screen.queryByText("actor-70")).not.toBeInTheDocument();
    const table = screen.getByRole("table");
    const scroller = table.parentElement as HTMLElement;
    fireEvent.scroll(scroller, { target: { scrollTop: 60 * 44 } });
    await waitFor(() => expect(screen.getByText("actor-70")).toBeInTheDocument());
  });
});
