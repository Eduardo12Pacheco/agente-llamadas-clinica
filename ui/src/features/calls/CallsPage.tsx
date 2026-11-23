import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Drawer } from "../../components/Drawer";
import { t } from "../../i18n/t";
import { useAuth } from "../../lib/auth";
import { useListNavigation } from "../../lib/keys";
import { CallDetail } from "./CallDetail";
import { CallList, type CallFilter, type CallTab } from "./CallList";
import { ContextPane } from "./ContextPane";
import { useCall, useCalls } from "./useCalls";
import { useCallEvents } from "./useCallEvents";

export function CallsPage() {
  const { user } = useAuth();
  const params = useParams();
  const navigate = useNavigate();
  const selectedId = params.id ?? null;
  const [tab, setTab] = useState<CallTab>("live");
  const [filter, setFilter] = useState<CallFilter>("all");
  const [search, setSearch] = useState("");
  const [contextOpen, setContextOpen] = useState(false);

  const callsQuery = useCalls({ limit: 50, q: search || undefined });
  const detailQuery = useCall(selectedId);
  useCallEvents();
  useCallEvents(selectedId ?? undefined);

  const rows = callsQuery.data ?? [];
  const base = tab === "live" ? rows.filter((call) => call.status === "active") : rows.filter((call) => call.status !== "active");
  const filtered = base.filter((call) => {
    if (filter === "all") return true;
    if (filter === "bot") return call.owner === "bot";
    if (filter === "human") return call.owner === "human";
    return call.status === filter;
  });
  const selectedSummary = rows.find((call) => call.id === selectedId) ?? null;

  useListNavigation({
    ids: filtered.map((call) => call.id),
    selected: selectedId,
    onSelect: (id) => navigate(`/llamadas/${id}`),
  });

  const openContext = () => setContextOpen(true);
  const viewTrace = () => navigate("/trazas");
  void user;
  void viewTrace;

  return (
    <div className="flex min-h-0 flex-1">
      <div className={selectedId ? "hidden w-full lg:flex lg:w-[320px] lg:shrink-0" : "flex w-full lg:w-[320px] lg:shrink-0"}>
        <CallList
          calls={filtered}
          selectedId={selectedId}
          tab={tab}
          filter={filter}
          search={search}
          loading={callsQuery.isLoading}
          error={callsQuery.isError}
          onTab={setTab}
          onFilter={setFilter}
          onSearch={setSearch}
          onSelect={(id) => navigate(`/llamadas/${id}`)}
          onRetry={() => void callsQuery.refetch()}
        />
      </div>
      <section className={selectedId ? "flex min-w-0 flex-1 flex-col" : "hidden min-w-0 flex-1 flex-col lg:flex"}>
        <CallDetail
          callId={selectedId}
          call={detailQuery.data ?? null}
          patientName={selectedSummary?.patient_name ?? null}
          loading={detailQuery.isLoading}
          error={detailQuery.isError}
          onRetry={() => void detailQuery.refetch()}
          onBack={() => navigate("/llamadas")}
          onOpenContext={openContext}
        />
      </section>
      {selectedId && detailQuery.data ? (
        <aside className="hidden w-[340px] shrink-0 border-l border-border bg-surface xl:flex">
          <ContextPane call={detailQuery.data} />
        </aside>
      ) : null}
      <Drawer
        open={contextOpen}
        onOpenChange={setContextOpen}
        title={t("calls.contextPatient")}
        closeLabel={t("calls.contextClose")}
      >
        {detailQuery.data ? <ContextPane call={detailQuery.data} /> : null}
      </Drawer>
    </div>
  );
}
