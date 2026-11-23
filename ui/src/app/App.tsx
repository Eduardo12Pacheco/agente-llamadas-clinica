import { BrowserRouter } from "react-router-dom";
import { ToastProvider } from "../components/Toast";
import { TooltipProvider } from "../components/Tooltip";
import { t } from "../i18n/t";
import { AuthProvider } from "../lib/auth";
import { QueryProvider } from "../lib/query";
import { AppRoutes } from "./routes";

export function App() {
  return (
    <AuthProvider>
      <QueryProvider>
        <TooltipProvider>
          <ToastProvider closeLabel={t("actions.close")}>
            <BrowserRouter>
              <AppRoutes />
            </BrowserRouter>
          </ToastProvider>
        </TooltipProvider>
      </QueryProvider>
    </AuthProvider>
  );
}
