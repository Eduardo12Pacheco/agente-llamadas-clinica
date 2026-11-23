import { PageHeader } from "../../components/PageHeader";
import { EmptyState } from "../../components/States";
import { t } from "../../i18n/t";
import { useLocation } from "react-router-dom";

export function PlaceholderPage() {
  const location = useLocation();
  const titles: Record<string, string> = {
    "/simulador": t("nav.simulator"),
    "/aprobaciones": t("nav.approvals"),
    "/agenda": t("nav.agenda"),
    "/auditoria": t("nav.audit"),
    "/trazas": t("nav.traces"),
    "/evaluacion": t("nav.evaluation"),
    "/ajustes": t("nav.settings"),
  };
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <PageHeader title={titles[location.pathname] ?? t("placeholder.title")} />
      <div className="flex flex-1 items-center justify-center">
        <EmptyState title={t("placeholder.title")} description={t("placeholder.body")} />
      </div>
    </div>
  );
}
