import { Navigate, Outlet, Route, Routes } from "react-router-dom";
import { Skeleton } from "../components/States";
import { Login } from "../features/auth/Login";
import { AgendaPage } from "../features/agenda/AgendaPage";
import { ApprovalsPage } from "../features/approvals/ApprovalsPage";
import { AuditPage } from "../features/audit/AuditPage";
import { CallsPage } from "../features/calls/CallsPage";
import { EvaluationPage } from "../features/evaluation/EvaluationPage";
import { SettingsPage } from "../features/settings/SettingsPage";
import { SimulatorPage } from "../features/simulator/SimulatorPage";
import { TracesPage } from "../features/traces/TracesPage";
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
          <Route path="/aprobaciones" element={<ApprovalsPage />} />
          <Route path="/agenda" element={<AgendaPage />} />
          <Route path="/auditoria" element={<AuditPage />} />
          <Route path="/trazas" element={<TracesPage />} />
          <Route path="/evaluacion" element={<EvaluationPage />} />
          <Route path="/ajustes" element={<SettingsPage />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/llamadas" replace />} />
    </Routes>
  );
}
