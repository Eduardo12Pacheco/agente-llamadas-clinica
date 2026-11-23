import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { jsonResponse, mockFetch, renderWithProviders, type FetchRoute } from "../../test-utils";
import { sessionRoute, trace } from "../test-helpers";
import { TracesPage, orderedSpans } from "./TracesPage";

function routes(list: () => Response | Promise<Response>, detail?: FetchRoute): FetchRoute[] {
  return [
    sessionRoute(),
    {
      match: (url) => /\/traces\/\d+$/.test(url),
      response: detail?.response ?? (() => jsonResponse(trace())),
    },
    { match: (url) => url.includes("/traces?"), response: list },
  ];
}

describe("TracesPage", () => {
  it("shows the loading skeleton", () => {
    mockFetch(routes(() => new Promise<Response>(() => undefined)));
    renderWithProviders(<TracesPage />, { route: "/trazas" });
    expect(document.querySelector("[aria-busy='true']")).not.toBeNull();
  });

  it("shows the empty state", async () => {
    mockFetch(routes(() => jsonResponse([])));
    renderWithProviders(<TracesPage />, { route: "/trazas" });
    expect(await screen.findByText("Todavía no hay trazas.")).toBeInTheDocument();
  });

  it("shows the error banner and retries the list", async () => {
    const user = userEvent.setup();
    let attempts = 0;
    mockFetch(
      routes(() => {
        attempts += 1;
        return attempts === 1 ? jsonResponse({ detail: "boom" }, 500) : jsonResponse([trace()]);
      }),
    );
    renderWithProviders(<TracesPage />, { route: "/trazas" });
    expect(await screen.findByText("No se pudieron cargar las trazas.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText("Voz")).toBeInTheDocument();
  });

  it("selects the first run and puts the voice spans first", async () => {
    mockFetch(routes(() => jsonResponse([trace()])));
    renderWithProviders(<TracesPage />, { route: "/trazas" });
    expect(await screen.findByText("Voz")).toBeInTheDocument();
    expect(screen.getByText("Stt")).toBeInTheDocument();
    expect(screen.getByText("Llm")).toBeInTheDocument();
    expect(screen.getByText("Tts")).toBeInTheDocument();
    expect(screen.getByText("Endpoint")).toBeInTheDocument();
    expect(screen.getByText("Agent")).toBeInTheDocument();
    expect(screen.getByText("Grafo")).toBeInTheDocument();
    expect(screen.getByText("Tokens entrada / salida")).toBeInTheDocument();
  });

  it("loads another trace when selected", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(
      routes(() => jsonResponse([trace(), trace({ id: 2, call_id: "CALL-2" })]), {
        match: (url) => /\/traces\/\d+$/.test(url),
        response: () => jsonResponse(trace({ id: 2, call_id: "CALL-2" })),
      }),
    );
    renderWithProviders(<TracesPage />, { route: "/trazas" });
    await user.click(await screen.findByRole("button", { name: "Abrir la traza de CALL-2" }));
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/traces/2"))).toBe(true),
    );
    expect((await screen.findAllByText("CALL-2")).length).toBeGreaterThan(0);
  });

  it("shows a detail error when the selected trace fails", async () => {
    mockFetch(
      routes(() => jsonResponse([trace()]), {
        match: (url) => /\/traces\/\d+$/.test(url),
        response: () => jsonResponse({ detail: "boom" }, 500),
      }),
    );
    renderWithProviders(<TracesPage />, { route: "/trazas" });
    expect(await screen.findByText("No se pudo cargar la traza.")).toBeInTheDocument();
  });

  it("moves through the run list with j/k", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(
      routes(() => jsonResponse([trace(), trace({ id: 2, call_id: "CALL-2" })]), {
        match: (url) => /\/traces\/\d+$/.test(url),
        response: () => jsonResponse(trace({ id: 2, call_id: "CALL-2" })),
      }),
    );
    renderWithProviders(<TracesPage />, { route: "/trazas" });
    await screen.findByText("Voz");
    await user.keyboard("j");
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/traces/2"))).toBe(true),
    );
  });

  it("orders voice spans before graph spans", () => {
    const ordered = orderedSpans([
      { name: "agent", duration_ms: 5 },
      { name: "tts", duration_ms: 5 },
      { name: "stt", duration_ms: 5 },
    ]);
    expect(ordered.map((span) => span.name)).toEqual(["stt", "tts", "agent"]);
  });
});
