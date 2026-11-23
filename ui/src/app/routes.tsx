import { Navigate, Outlet, Route, Routes } from "react-router-dom";
import { Skeleton } from "../components/States";
import { Login } from "../features/auth/Login";
import { SimulatorPage } from "../features/simulator/SimulatorPage";
import { CallsPage } from "../features/calls/CallsPage";
import { PlaceholderPage } from "../features/common/PlaceholderPage";
import { useAuth } from "../lib/auth";
import { Shell } from "./Shell";

function RequireAuth() {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex h-full items-center justify-center p-8">
        <div className="w-full max-w-sm">
          <Skeleton rows={4} />
        </div>
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <Outlet />;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<RequireAuth />}>
        <Route element={<Shell />}>
          <Route index element={<Navigate to="/llamadas" replace />} />
          <Route path="/llamadas" element={<CallsPage />} />
          <Route path="/llamadas/:id" element={<CallsPage />} />
          <Route path="/simulador" element={<SimulatorPage />} />
          <Route path="/aprobaciones" element={<PlaceholderPage />} />
          <Route path="/agenda" element={<PlaceholderPage />} />
          <Route path="/auditoria" element={<PlaceholderPage />} />
          <Route path="/trazas" element={<PlaceholderPage />} />
          <Route path="/evaluacion" element={<PlaceholderPage />} />
          <Route path="/ajustes" element={<PlaceholderPage />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/llamadas" replace />} />
    </Routes>
  );
}
