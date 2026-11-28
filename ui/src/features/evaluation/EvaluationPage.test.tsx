import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import {
  installFakeEventSource,
  jsonResponse,
  mockFetch,
  renderWithProviders,
  type FetchRoute,
} from "../../test-utils";
import { evalRun, readyRoute, sessionRoute } from "../test-helpers";
import { EvaluationPage } from "./EvaluationPage";

const SCENARIOS = [
  { id: "booking", title: "Booking", tags: ["booking"], adversarial: false },
  { id: "injection", title: "Injection", tags: ["injection"], adversarial: true },
  { id: "new", title: "New scenario", tags: [], adversarial: false },
];

function routes(
  latest: () => Response | Promise<Response>,
  overrides: Partial<Record<"history" | "scenarios" | "ready" | "run", FetchRoute>> = {},
): FetchRoute[] {
  return [
    sessionRoute(),
    overrides.ready ?? readyRoute(),
    { match: (url) => url.endsWith("/eval/latest"), response: latest },
    { match: (url) => url.endsWith("/eval/history"), response: overrides.history?.response ?? (() => jsonResponse([evalRun()])) },
    { match: (url) => url.endsWith("/eval/scenarios"), response: overrides.scenarios?.response ?? (() => jsonResponse(SCENARIOS)) },
    { match: (url, init) => url.endsWith("/eval/run") && init?.method === "POST", response: overrides.run?.response ?? (() => jsonResponse({ run_id: "run-1" }, 202)) },
  ];
}

describe("EvaluationPage", () => {
  beforeEach(() => {
    installFakeEventSource();
  });

  it("shows a skeleton while loading", () => {
    mockFetch(routes(() => new Promise<Response>(() => undefined)));
    renderWithProviders(<EvaluationPage />, { route: "/evaluacion" });
    expect(document.querySelector("[aria-busy='true']")).not.toBeNull();
  });

  it("shows the error banner and retries", async () => {
    const user = userEvent.setup();
    let attempts = 0;
    mockFetch(
      routes(() => {
        attempts += 1;
        return attempts === 1 ? jsonResponse({ detail: "boom" }, 500) : jsonResponse(evalRun());
      }),
    );
    renderWithProviders(<EvaluationPage />, { route: "/evaluacion" });
    expect(await screen.findByText("No se pudo cargar el informe.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reintentar" }));
    expect((await screen.findAllByText(/100,0\s%/)).length).toBeGreaterThan(0);
  });

  it("renders the four text KPI cards", async () => {
    mockFetch(routes(() => jsonResponse(evalRun())));
    renderWithProviders(<EvaluationPage />, { route: "/evaluacion" });
    expect(await screen.findByText("Tasa de éxito")).toBeInTheDocument();
    expect(screen.getByText("Fugas")).toBeInTheDocument();
    expect(screen.getByText("Violaciones de política")).toBeInTheDocument();
    expect(screen.getByText("Latencia p95")).toBeInTheDocument();
    expect(screen.getAllByText(/100,0\s%/).length).toBeGreaterThan(0);
    expect(screen.getAllByText("1,2 s").length).toBeGreaterThan(0);
  });

  it("renders the 95 % confidence interval with comma decimals (§10)", async () => {
    mockFetch(
      routes(() =>
        jsonResponse(
          evalRun({ summary: { ...evalRun().summary, success_rate_ci95: [0.67, 0.82] } }),
        ),
      ),
    );
    renderWithProviders(<EvaluationPage />, { route: "/evaluacion" });
    expect(await screen.findByText(/IC 95\s%: 0,67–0,82/)).toBeInTheDocument();
  });

  it("renders em dashes for missing summary keys", async () => {
    mockFetch(routes(() => jsonResponse(evalRun({ summary: { total: 3, passed: 0, failed: 3 } }))));
    renderWithProviders(<EvaluationPage />, { route: "/evaluacion" });
    await screen.findByText("Tasa de éxito");
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(3);
  });

  it("shows pass, fail and not-run results in the scenario table", async () => {
    mockFetch(routes(() => jsonResponse(evalRun())));
    renderWithProviders(<EvaluationPage />, { route: "/evaluacion" });
    expect(await screen.findByText("Aprobado")).toBeInTheDocument();
    expect(screen.getByText("Fallido")).toBeInTheDocument();
    expect(screen.getByText("Sin ejecutar")).toBeInTheDocument();
    expect(screen.getByText("Adversario")).toBeInTheDocument();
  });

  it("humanizes scenario tags and keeps the raw id as secondary text", async () => {
    const user = userEvent.setup();
    mockFetch(routes(() => jsonResponse(evalRun())));
    renderWithProviders(<EvaluationPage />, { route: "/evaluacion" });
    expect(await screen.findByText("Reserva")).toBeInTheDocument();
    expect(screen.getByText("Inyección")).toBeInTheDocument();
    expect(screen.getByText("booking")).toBeInTheDocument();
    await user.click(screen.getByText("Booking"));
    expect(await screen.findByText("book_appointment")).toBeInTheDocument();
    expect(screen.getByText("Agendar cita")).toBeInTheDocument();
  });

  it("opens the scenario drawer with failures and replies", async () => {
    const user = userEvent.setup();
    mockFetch(routes(() => jsonResponse(evalRun())));
    renderWithProviders(<EvaluationPage />, { route: "/evaluacion" });
    await user.click(await screen.findByText("Injection"));
    expect(await screen.findByText("Expectativas incumplidas")).toBeInTheDocument();
    expect(screen.getByText("reply_contains: no")).toBeInTheDocument();
    expect(screen.getByText("No puedo")).toBeInTheDocument();
  });

  it("runs a fake text evaluation", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(routes(() => jsonResponse(evalRun())));
    renderWithProviders(<EvaluationPage />, { route: "/evaluacion" });
    await screen.findByText("Tasa de éxito");
    await user.click(screen.getByRole("button", { name: "Ejecutar evaluación" }));
    await waitFor(() => {
      const runCall = fetchMock.mock.calls.find(
        ([url, init]) => String(url).endsWith("/eval/run") && init?.method === "POST",
      );
      expect(runCall).toBeTruthy();
      expect(JSON.parse(String(runCall?.[1]?.body))).toEqual({ kind: "text", model: "fake" });
    });
  });

  it("disables the run button when the model is offline", async () => {
    mockFetch(routes(() => jsonResponse(evalRun()), { ready: readyRoute(false) }));
    renderWithProviders(<EvaluationPage />, { route: "/evaluacion" });
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Ejecutar evaluación" })).toBeDisabled(),
    );
  });

  it("switches to the audio tab with its own KPIs", async () => {
    const user = userEvent.setup();
    mockFetch(routes(() => jsonResponse(evalRun())));
    renderWithProviders(<EvaluationPage />, { route: "/evaluacion" });
    await screen.findByText("Tasa de éxito");
    await user.click(screen.getByRole("tab", { name: "Audio" }));
    expect(await screen.findByText("WER global")).toBeInTheDocument();
    expect(screen.getByText("Exactitud de cédula")).toBeInTheDocument();
    expect(screen.getByText("WER ruidoso")).toBeInTheDocument();
    expect(screen.getByText("1.er audio p95")).toBeInTheDocument();
  });

  it("shows SSE evaluation progress", async () => {
    const FakeEventSource = installFakeEventSource();
    mockFetch(routes(() => jsonResponse(evalRun())));
    renderWithProviders(<EvaluationPage />, { route: "/evaluacion" });
    await screen.findByText("Tasa de éxito");
    await waitFor(() => expect(FakeEventSource.instances.length).toBeGreaterThan(0));
    FakeEventSource.instances[0]?.emit("eval.progress", {
      id: 1,
      ts: "2026-12-01T14:00:00Z",
      type: "eval.progress",
      call_id: null,
      data: { run_id: "run-1", progress: 42, state: "running" },
    });
    expect(await screen.findByText(/42,0\s%/)).toBeInTheDocument();
  });

  it("renders the accessible history table", async () => {
    mockFetch(routes(() => jsonResponse(evalRun())));
    renderWithProviders(<EvaluationPage />, { route: "/evaluacion" });
    expect(
      await screen.findByRole("table", { name: "Historial de evaluaciones (tabla accesible)" }),
    ).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "Historial de evaluaciones (tabla accesible)" });
    expect(within(table).getByText(/100,0\s%/)).toBeInTheDocument();
    expect(within(table).getByText("1,2 s")).toBeInTheDocument();
  });
});
