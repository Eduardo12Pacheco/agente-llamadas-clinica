import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { jsonResponse, mockFetch, renderWithProviders, SESSION } from "../../test-utils";
import { Login } from "./Login";

function loginRoutes(response: () => Response) {
  return [
    { match: (url: string) => url.endsWith("/auth/me"), response: () => jsonResponse({ detail: "not authenticated" }, 401) },
    { match: (url: string) => url.endsWith("/auth/login"), response },
    { match: (url: string) => url.endsWith("/auth/logout"), response: () => new Response(null, { status: 204 }) },
  ];
}

function renderLogin() {
  return renderWithProviders(
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/llamadas" element={<p>pantalla de llamadas</p>} />
    </Routes>,
    { route: "/login" },
  );
}

describe("Login", () => {
  it("renders the design-system card, demo hint and synthetic footer", async () => {
    mockFetch(loginRoutes(() => jsonResponse(SESSION)));
    renderLogin();
    expect(await screen.findByRole("heading", { name: "Ingresar a la consola" })).toBeInTheDocument();
    expect(screen.getByText(/Usuarios de demo/)).toBeInTheDocument();
    expect(screen.getByText(/Clínica ficticia con datos sintéticos/)).toBeInTheDocument();
  });

  it("logs in and navigates to the calls screen", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(loginRoutes(() => jsonResponse(SESSION)));
    renderLogin();
    await user.type(await screen.findByLabelText("Usuario"), "recepcion");
    await user.type(screen.getByLabelText("Contraseña"), "secret");
    await user.click(screen.getByRole("button", { name: "Ingresar" }));
    expect(await screen.findByText("pantalla de llamadas")).toBeInTheDocument();
    const loginCall = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/auth/login"));
    expect(JSON.parse(String(loginCall?.[1]?.body))).toEqual({ username: "recepcion", password: "secret" });
  });

  it("shows the invalid-credentials message on 401", async () => {
    const user = userEvent.setup();
    mockFetch(loginRoutes(() => jsonResponse({ detail: "invalid credentials" }, 401)));
    renderLogin();
    await user.type(await screen.findByLabelText("Usuario"), "recepcion");
    await user.type(screen.getByLabelText("Contraseña"), "bad");
    await user.click(screen.getByRole("button", { name: "Ingresar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Usuario o contraseña incorrectos.");
  });

  it("shows the rate-limit message on 429", async () => {
    const user = userEvent.setup();
    mockFetch(loginRoutes(() => jsonResponse({ detail: "too many" }, 429)));
    renderLogin();
    await user.type(await screen.findByLabelText("Usuario"), "recepcion");
    await user.type(screen.getByLabelText("Contraseña"), "bad");
    await user.click(screen.getByRole("button", { name: "Ingresar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Demasiados intentos");
  });
});
