import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";
import {
  installFakeEventSource,
  jsonResponse,
  mockFetch,
  renderWithProviders,
  SESSION,
  type FetchRoute,
} from "../../test-utils";
import { CallsPage } from "./CallsPage";

const PATIENT = "P0001";

function summary(id: string, name: string, status = "active") {
  return {
    id,
    channel: "browser",
    started_at: "2026-12-01T14:00:00Z",
    duration_ms: status === "active" ? null : 120_000,
    owner: "bot",
    status,
    patient_id: PATIENT,
    patient_name: name,
    verified: true,
    last_text: "Quiero una limpieza",
    latency_p50_ms: 900,
  };
}

function detail(id: string, name: string) {
  return {
    ...summary(id, name),
    ended_at: null,
    end_reason: null,
    caller_label: "browser",
    risk_score: 0,
    summary: "Resumen de prueba",
    turns: [
      { idx: 0, role: "caller", source: "speech", text: "Hola", interrupted: false, confidence: null, endpoint_ms: null, stt_ms: null, llm_first_token_ms: null, llm_total_ms: null, tts_first_chunk_ms: null, first_audio_ms: null },
      { idx: 1, role: "agent", source: "text", text: "Buenos días", interrupted: false, confidence: null, endpoint_ms: 700, stt_ms: 400, llm_first_token_ms: 300, llm_total_ms: 650, tts_first_chunk_ms: 180, first_audio_ms: 980 },
    ],
    ticket: null,
    events: [],
  };
}

function baseRoutes(calls: () => Response | Promise<Response>): FetchRoute[] {
  return [
    { match: (url: string) => url.endsWith("/auth/me"), response: () => jsonResponse(SESSION) },
    { match: (url: string) => url.endsWith("/ready"), response: () => jsonResponse({ ready: true, db: true, llm: { ok: true, detail: "model" }, stt: { ok: true, detail: "fake" }, tts: { ok: true, detail: "fake" }, vad: { ok: true, detail: "silero" }, sip: { ok: false, detail: "disabled" } }) },
    { match: (url: string) => /\/calls\/[^?]+$/.test(url), response: () => jsonResponse(detail("CALL-1", "Ana Torres")) },
    { match: (url: string) => url.includes("/patients/"), response: () => jsonResponse({ id: PATIENT, full_name: "Ana Torres", cedula: "2801234564", birth_date: "1990-01-01", sex: "F", phone: "+593 99 000 1001", email: "ana@paciente.example", preferred_branch: "URD", insurer: null, guardian_id: null }) },
    { match: (url: string) => url.includes("/calls?"), response: calls },
  ];
}

function renderPage() {
  return renderWithProviders(
    <Routes>
      <Route path="/llamadas" element={<CallsPage />} />
      <Route path="/llamadas/:id" element={<CallsPage />} />
    </Routes>,
    { route: "/llamadas" },
  );
}

describe("CallsPage", () => {
  beforeEach(() => {
    installFakeEventSource();
  });

  it("shows skeleton rows while the list loads, then empty state", async () => {
    let release: (response: Response) => void = () => undefined;
    const pending = new Promise<Response>((done) => {
      release = done;
    });
    mockFetch(baseRoutes(() => pending));
    renderPage();
    expect(document.querySelector("[aria-busy='true']")).not.toBeNull();
    release(jsonResponse([]));
    expect(await screen.findByText("No hay llamadas en vivo.")).toBeInTheDocument();
  });

  it("shows the error banner and retries", async () => {
    const user = userEvent.setup();
    let attempts = 0;
    const fetchMock = mockFetch(
      baseRoutes(() => {
        attempts += 1;
        return attempts === 1 ? jsonResponse({ detail: "boom" }, 500) : jsonResponse([summary("CALL-1", "Ana Torres")]);
      }),
    );
    renderPage();
    expect(await screen.findByText("No se pudieron cargar las llamadas.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText("Ana Torres")).toBeInTheDocument();
    const callsCalls = fetchMock.mock.calls.filter(([url]) => String(url).includes("/calls?"));
    expect(callsCalls.length).toBeGreaterThanOrEqual(2);
  });

  it("uses an icon search field with one accessible label and scrollable filter pills", async () => {
    mockFetch(baseRoutes(() => jsonResponse([summary("CALL-1", "Ana Torres")])));
    renderPage();
    const search = await screen.findByRole("searchbox", { name: "Buscar llamadas" });
    expect(search).toHaveAttribute("placeholder", "Nombre, texto o ID");
    expect(screen.queryByText("Buscar por nombre, texto o ID")).not.toBeInTheDocument();
    expect(screen.getByTestId("call-filters")).toHaveClass("overflow-x-auto");
  });

  it("updates the list when an SSE event arrives", async () => {
    const FakeEventSource = installFakeEventSource();
    const calls = [summary("CALL-1", "Ana Torres")];
    mockFetch(baseRoutes(() => jsonResponse(calls)));
    renderPage();
    expect(await screen.findByText("Ana Torres")).toBeInTheDocument();
    await waitFor(() => expect(FakeEventSource.instances.length).toBeGreaterThan(0));
    calls.push(summary("CALL-2", "Luis Vera"));
    FakeEventSource.instances[0]?.emit("call.started", { id: 1, ts: "2026-12-01T14:00:00Z", type: "call.started", call_id: null, data: {} });
    expect(await screen.findByText("Luis Vera")).toBeInTheDocument();
  });

  it("renders history durations in the design-system units", async () => {
    mockFetch(baseRoutes(() => jsonResponse([{ ...summary("CALL-1", "Ana Torres", "ended"), duration_ms: 134_000 }])));
    renderPage();
    await userEvent.click(await screen.findByRole("tab", { name: "Historial" }));
    expect(await screen.findByText("Ana Torres")).toBeInTheDocument();
    expect(await screen.findByText("2 min 14 s")).toBeInTheDocument();
    expect(screen.queryByText("00:00")).not.toBeInTheDocument();
  });

  it("opens the call detail with j/k keyboard navigation", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(
      baseRoutes(() => jsonResponse([summary("CALL-1", "Ana Torres"), summary("CALL-2", "Luis Vera")])),
    );
    renderPage();
    await screen.findByText("Ana Torres");
    await user.keyboard("j");
    await waitFor(() => {
      expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/calls/CALL-1"))).toBe(true);
    });
    expect(await screen.findByText("Buenos días")).toBeInTheDocument();
  });
});
