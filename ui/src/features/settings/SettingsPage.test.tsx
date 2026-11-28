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
import { policyTool, sessionRoute } from "../test-helpers";
import { SettingsPage } from "./SettingsPage";

const VOICE = "es_ES-davefx-medium";

function settingsPayload(overrides: Record<string, unknown> = {}) {
  return {
    values: {
      llm_provider: "ollama",
      llm_model: "qwen2.5:7b-instruct",
      stt_model: "small",
      tts_voice: VOICE,
      tts_length_scale: 1,
      barge_in: true,
      no_speech_timeout_s: 8,
      recording_enabled: false,
      recording_retention_days: 30,
      twilio_enabled: false,
      ...overrides,
    },
    secrets: { openai: { configured: false } },
    stt_models: [{ name: "small", installed: true, size: 100 }],
    voices: [{ name: VOICE, installed: true, license: "CC0", size: 100 }],
    devices: {
      inputs: [{ index: 0, name: "Micrófono interno", default: true }],
      outputs: [{ index: 1, name: "Altavoces", default: true }],
    },
  };
}

function routes(
  settings: () => Response | Promise<Response>,
  role: "recepcion" | "clinician" | "admin" = "admin",
  extra: FetchRoute[] = [],
): FetchRoute[] {
  return [
    sessionRoute(role),
    {
      match: (url, init) => url.endsWith("/settings") && (init?.method ?? "GET") === "GET",
      response: settings,
    },
    { match: (url, init) => url.endsWith("/settings") && (init?.method ?? "GET") === "PUT", response: () => jsonResponse(settingsPayload()) },
    { match: (url) => url.endsWith("/settings/secrets/openai"), response: () => new Response(null, { status: 204 }) },
    { match: (url) => url.endsWith("/settings/test-llm"), response: () => jsonResponse({ ok: true, detail: "ok" }) },
    { match: (url) => url.includes("/settings/stt/download"), response: () => jsonResponse({ ok: true }) },
    { match: (url) => url.endsWith("/sip/status"), response: () => jsonResponse({ enabled: true, audiosocket_listening: true, ami_ok: false, endpoints: { "100": "online", "300": "offline" }, detail: "" }) },
    { match: (url) => url.endsWith("/policy/tools"), response: () => jsonResponse([policyTool(), policyTool({ tool: "get_price", requires_verified: false, risk: "low", approval: false, readback: false })]) },
    { match: (url) => url.endsWith("/admin/seed"), response: () => jsonResponse({ ok: true, patients: 60, appointments: 90, minors: 8, clinical_records: 60 }) },
    { match: (url) => url.includes("/privacy/erase/"), response: () => jsonResponse({ ok: true, patient_id: "P0001" }) },
    ...extra,
  ];
}

describe("SettingsPage", () => {
  beforeEach(() => {
    installFakeEventSource();
  });

  it("shows a skeleton and then the form cards", async () => {
    mockFetch(routes(() => jsonResponse(settingsPayload())));
    renderWithProviders(<SettingsPage />, { route: "/ajustes" });
    expect(document.querySelector("[aria-busy='true']")).not.toBeNull();
    expect(await screen.findByText("Proveedor")).toBeInTheDocument();
    expect(screen.getByText("Velocidad")).toBeInTheDocument();
    expect(screen.getAllByText("Políticas").length).toBeGreaterThan(0);
  });

  it("humanizes the demo provider, tool names and risk labels", async () => {
    const user = userEvent.setup();
    mockFetch(routes(() => jsonResponse(settingsPayload())));
    renderWithProviders(<SettingsPage />, { route: "/ajustes" });
    await user.click(await screen.findByLabelText("Proveedor"));
    expect(await screen.findByRole("option", { name: "Modelo demo" })).toBeInTheDocument();
    expect(screen.getByText("Cancelar cita")).toBeInTheDocument();
    expect(screen.getByText("cancel_appointment")).toBeInTheDocument();
    expect(screen.getAllByText("Riesgo medio").length).toBeGreaterThan(0);
  });

  it("shows the error banner and retries", async () => {
    const user = userEvent.setup();
    let attempts = 0;
    mockFetch(
      routes(() => {
        attempts += 1;
        return attempts === 1 ? jsonResponse({ detail: "boom" }, 500) : jsonResponse(settingsPayload());
      }),
    );
    renderWithProviders(<SettingsPage />, { route: "/ajustes" });
    expect(await screen.findByText("Algo salió mal")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText("Proveedor")).toBeInTheDocument();
  });

  it("saves only the edited values as admin", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(routes(() => jsonResponse(settingsPayload())));
    renderWithProviders(<SettingsPage />, { route: "/ajustes" });
    await screen.findByText("Proveedor");
    const modelInput = screen.getByLabelText("Modelo");
    await user.clear(modelInput);
    await user.type(modelInput, "qwen2.5:3b-instruct");
    await user.click(screen.getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() => {
      const call = fetchMock.mock.calls.find(
        ([url, init]) => String(url).endsWith("/settings") && init?.method === "PUT",
      );
      expect(call).toBeTruthy();
      expect(JSON.parse(String(call?.[1]?.body))).toEqual({
        values: { llm_model: "qwen2.5:3b-instruct" },
      });
    });
  });

  it("disables edits and hides erase controls for recepcion", async () => {
    mockFetch(routes(() => jsonResponse(settingsPayload()), "recepcion"));
    renderWithProviders(<SettingsPage />, { route: "/ajustes" });
    await screen.findByText("Proveedor");
    expect(screen.getByLabelText("Modelo")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Guardar cambios" })).toBeDisabled();
    expect(screen.queryByText("Eliminar datos de un paciente")).not.toBeInTheDocument();
    expect(screen.getByText("Solo un administrador puede eliminar datos.")).toBeInTheDocument();
  });

  it("stores the OpenAI key write-only and clears the field", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(routes(() => jsonResponse(settingsPayload())));
    renderWithProviders(<SettingsPage />, { route: "/ajustes" });
    const key = await screen.findByLabelText("Clave de OpenAI");
    await user.type(key, "sk-test-value-12345678901234567890");
    await user.click(screen.getByRole("button", { name: "Guardar" }));
    await waitFor(() => {
      const call = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/settings/secrets/openai"));
      expect(call).toBeTruthy();
      expect(JSON.parse(String(call?.[1]?.body))).toEqual({
        api_key: "sk-test-value-12345678901234567890",
      });
    });
    await waitFor(() => expect(key).toHaveValue(""));
    expect(screen.getByText("Sin configurar")).toBeInTheDocument();
  });

  it("tests the model connection", async () => {
    const user = userEvent.setup();
    mockFetch(routes(() => jsonResponse(settingsPayload())));
    renderWithProviders(<SettingsPage />, { route: "/ajustes" });
    await screen.findByText("Proveedor");
    await user.click(screen.getByRole("button", { name: "Probar conexión" }));
    expect(await screen.findByText("Conexión correcta.")).toBeInTheDocument();
  });

  it("starts an STT model download", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(routes(() => jsonResponse(settingsPayload())));
    renderWithProviders(<SettingsPage />, { route: "/ajustes" });
    await screen.findByText("Proveedor");
    await user.click(screen.getByRole("button", { name: "Descargar" }));
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([url]) => String(url).includes("/settings/stt/download?model=small")),
      ).toBe(true),
    );
  });

  it("renders the deterministic policy table", async () => {
    mockFetch(routes(() => jsonResponse(settingsPayload())));
    renderWithProviders(<SettingsPage />, { route: "/ajustes" });
    expect(await screen.findByText("cancel_appointment")).toBeInTheDocument();
    expect(screen.getByText("get_price")).toBeInTheDocument();
    expect(screen.getByText("Controles deterministas aplicados por el servidor, no por el prompt.")).toBeInTheDocument();
  });

  it("renders the SIP status and recording consent", async () => {
    mockFetch(routes(() => jsonResponse(settingsPayload())));
    renderWithProviders(<SettingsPage />, { route: "/ajustes" });
    expect(await screen.findByText("Escucha AudioSocket")).toBeInTheDocument();
    expect(screen.getByText("Escuchando")).toBeInTheDocument();
    expect(screen.getByText("Extensión 100")).toBeInTheDocument();
    expect(screen.getByText(/Esta llamada será grabada con fines de calidad/)).toBeInTheDocument();
  });

  it("seeds demo data as admin", async () => {
    const user = userEvent.setup();
    mockFetch(routes(() => jsonResponse(settingsPayload())));
    renderWithProviders(<SettingsPage />, { route: "/ajustes" });
    await user.click(await screen.findByRole("button", { name: "Cargar datos de demostración" }));
    expect(await screen.findByText("Datos cargados: 60 pacientes, 90 citas.")).toBeInTheDocument();
  });

  it("requires typing the exact patient id before erasing", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(routes(() => jsonResponse(settingsPayload())));
    renderWithProviders(<SettingsPage />, { route: "/ajustes" });
    await screen.findByText("Proveedor");
    const target = screen.getByLabelText("Paciente");
    const open = screen.getByRole("button", { name: "Eliminar datos" });
    expect(open).toBeDisabled();
    await user.type(target, "P0001");
    expect(open).toBeEnabled();
    await user.click(open);
    const dialog = await screen.findByRole("dialog");
    const confirm = within(dialog).getByRole("button", { name: "Eliminar datos" });
    expect(confirm).toBeDisabled();
    const typed = within(dialog).getByLabelText("Escriba el ID exacto (por ejemplo P0001)");
    await user.type(typed, "P0002");
    expect(confirm).toBeDisabled();
    await user.clear(typed);
    await user.type(typed, "P0001");
    expect(confirm).toBeEnabled();
    await user.click(confirm);
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          ([url, init]) => String(url).includes("/privacy/erase/P0001") && init?.method === "POST",
        ),
      ).toBe(true),
    );
  });

  it("saves the recording switch", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(routes(() => jsonResponse(settingsPayload())));
    renderWithProviders(<SettingsPage />, { route: "/ajustes" });
    await screen.findByText("Proveedor");
    await user.click(screen.getByLabelText("Grabar llamadas (con consentimiento)"));
    await user.click(screen.getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() => {
      const call = fetchMock.mock.calls.find(
        ([url, init]) => String(url).endsWith("/settings") && init?.method === "PUT",
      );
      expect(JSON.parse(String(call?.[1]?.body))).toEqual({ values: { recording_enabled: true } });
    });
  });

  it("shows the synthetic footer in Acerca de", async () => {
    mockFetch(routes(() => jsonResponse(settingsPayload())));
    renderWithProviders(<SettingsPage />, { route: "/ajustes" });
    expect(
      await screen.findByText("Clínica ficticia con datos sintéticos — demostración de portafolio."),
    ).toBeInTheDocument();
    expect(screen.getByText("MIT")).toBeInTheDocument();
  });
});
