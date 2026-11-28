import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import {
  installFakeEventSource,
  jsonResponse,
  mockFetch,
  renderWithProviders,
  SESSION,
  type FetchRoute,
} from "../../test-utils";
import { TooltipProvider } from "../../components/Tooltip";
import { SimulatorPage } from "./SimulatorPage";

const SCENARIOS = [
  {
    id: "book-limpieza",
    title: "Agendar limpieza",
    description: "Paciente existente agenda una limpieza.",
    patient: "P0003",
    turns: 6,
  },
  {
    id: "precios",
    title: "Consultar precios",
    description: "El paciente pregunta por precios y horarios.",
    patient: null,
    turns: 2,
  },
];

const READY = {
  ready: true,
  db: true,
  llm: { ok: true, detail: "qwen2.5:7b-instruct" },
  stt: { ok: true, detail: "fake" },
  tts: { ok: true, detail: "fake" },
  vad: { ok: true, detail: "silero" },
  sip: { ok: false, detail: "disabled" },
};

function routes(overrides: FetchRoute[] = []): FetchRoute[] {
  return [
    ...overrides,
    { match: (url) => url.endsWith("/auth/me"), response: () => jsonResponse(SESSION) },
    { match: (url) => url.endsWith("/ready"), response: () => jsonResponse(READY) },
    {
      match: (url) => url.endsWith("/sim/scenarios"),
      response: () => jsonResponse(SCENARIOS),
    },
    {
      match: (url) => url.includes("/sim/scenarios/") && url.endsWith("/play"),
      response: () => jsonResponse({ call_id: "CALL-SIM" }),
    },
  ];
}

function renderPage() {
  return renderWithProviders(
    <TooltipProvider>
      <SimulatorPage />
    </TooltipProvider>,
    { route: "/simulador" },
  );
}

describe("SimulatorPage", () => {
  beforeEach(() => {
    installFakeEventSource();
  });

  it("lists the scripted scenarios with their note", async () => {
    mockFetch(routes());
    renderPage();
    expect(await screen.findByText("Agendar limpieza")).toBeInTheDocument();
    expect(screen.getByText("Consultar precios")).toBeInTheDocument();
    expect(screen.getByText(/no se reproduce/)).toBeInTheDocument();
    expect(screen.getByText("Listo para llamar")).toBeInTheDocument();
  });

  it("shows the scenario error banner and retries the query", async () => {
    const user = userEvent.setup();
    let attempts = 0;
    mockFetch(
      routes([
        {
          match: (url) => url.endsWith("/sim/scenarios"),
          response: () => {
            attempts += 1;
            return attempts === 1
              ? jsonResponse({ detail: "boom" }, 500)
              : jsonResponse(SCENARIOS);
          },
        },
      ]),
    );
    renderPage();
    expect(await screen.findByText("No se pudieron cargar los escenarios.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Reintentar/ }));
    expect(await screen.findByText("Agendar limpieza")).toBeInTheDocument();
  });

  it("plays a scenario and renders its streamed transcript and state", async () => {
    const user = userEvent.setup();
    const FakeEventSource = installFakeEventSource();
    const fetchMock = mockFetch(routes());
    renderPage();
    const playButtons = await screen.findAllByRole("button", { name: "Reproducir escenario" });
    await user.click(playButtons[0] as HTMLElement);
    await waitFor(() => expect(FakeEventSource.instances.length).toBeGreaterThan(0));
    expect(
      fetchMock.mock.calls.some(
        ([url, init]) =>
          String(url).includes("/sim/scenarios/book-limpieza/play") &&
          (init as RequestInit | undefined)?.method === "POST",
      ),
    ).toBe(true);
    expect(await screen.findByText("En curso")).toBeInTheDocument();
    expect(screen.queryByText("Listo para llamar")).not.toBeInTheDocument();
    expect(document.querySelector('[data-state="idle"]')).toBeNull();
    const source = FakeEventSource.instances[0];
    source?.emit("call.state", {
      id: 1,
      ts: "2026-12-01T14:00:00Z",
      type: "call.state",
      call_id: "CALL-SIM",
      data: { value: "listening" },
    });
    source?.emit("transcript.turn", {
      id: 2,
      ts: "2026-12-01T14:00:01Z",
      type: "transcript.turn",
      call_id: "CALL-SIM",
      data: { role: "agent", text: "Buenos días, ¿en qué le ayudo?", turn: 1 },
    });
    expect(await screen.findByText("Escuchando")).toBeInTheDocument();
    expect(document.querySelector('[data-state="listening"]')).not.toBeNull();
    expect(screen.queryByText("Conectando…")).not.toBeInTheDocument();
    expect(await screen.findByText("Buenos días, ¿en qué le ayudo?")).toBeInTheDocument();
    expect((await screen.findAllByText(/Escenario en curso: Agendar limpieza/)).length).toBeGreaterThan(0);
  });
});
