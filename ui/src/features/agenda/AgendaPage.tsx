import { useQuery } from "@tanstack/react-query";
import { CalendarDays } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import { Drawer } from "../../components/Drawer";
import { IdValue } from "../../components/IdValue";
import { Select } from "../../components/Select";
import { EmptyState, ErrorBanner, Skeleton } from "../../components/States";
import { WeekGrid, type GridAppointment, guayaquilWallClock } from "../../components/WeekGrid";
import { t } from "../../i18n/t";
import { api, type Appointment } from "../../lib/api";
import { formatDate, formatTime, shortId } from "../../lib/format";
import { useAgenda } from "./useAgenda";

const DAYS = [
  t("agenda.weekdayMon"),
  t("agenda.weekdayTue"),
  t("agenda.weekdayWed"),
  t("agenda.weekdayThu"),
  t("agenda.weekdayFri"),
  t("agenda.weekdaySat"),
];

function startOfWeek(iso: string): Date {
  const wall = guayaquilWallClock(iso);
  const local = new Date(wall.year, wall.month - 1, wall.day);
  const offset = (local.getDay() + 6) % 7;
  return new Date(local.getTime() - offset * 24 * 60 * 60 * 1000);
}

function isoFor(date: Date, end = false): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}T${end ? "23:59:59" : "00:00:00"}-05:00`;
}

function addDays(date: Date, days: number): Date {
  return new Date(date.getTime() + days * 24 * 60 * 60 * 1000);
}

function serviceLabel(code: string): string {
  const labels: Record<string, string> = {
    CON: t("agenda.svcCON"),
    LIM: t("agenda.svcLIM"),
    RES: t("agenda.svcRES"),
    END: t("agenda.svcEND"),
    ENM: t("agenda.svcENM"),
    EXT: t("agenda.svcEXT"),
    BLA: t("agenda.svcBLA"),
    ORV: t("agenda.svcORV"),
    ORC: t("agenda.svcORC"),
    PED: t("agenda.svcPED"),
    PER: t("agenda.svcPER"),
    IMV: t("agenda.svcIMV"),
  };
  return labels[code] ?? code;
}

function practitionerLabel(id: string): string {
  const labels: Record<string, string> = {
    D01: t("agenda.d01"),
    D02: t("agenda.d02"),
    D03: t("agenda.d03"),
    D04: t("agenda.d04"),
    D05: t("agenda.d05"),
  };
  return labels[id] ?? id;
}

function branchLabel(code: string): string {
  if (code === "URD") return t("agenda.branchURD");
  if (code === "SAM") return t("agenda.branchSAM");
  return code;
}

function statusLabel(status: string): string {
  const labels: Record<string, string> = {
    scheduled: t("agenda.statusScheduled"),
    completed: t("agenda.statusCompleted"),
    cancelled: t("agenda.statusCancelled"),
    no_show: t("agenda.statusNoShow"),
  };
  return labels[status] ?? status;
}

function statusTone(status: string): "accent" | "success" | "neutral" | "warning" {
  if (status === "completed") return "success";
  if (status === "cancelled") return "neutral";
  if (status === "no_show") return "warning";
  return "accent";
}

export function AgendaPage() {
  const navigate = useNavigate();
  const [branch, setBranch] = useState("");
  const [practitioner, setPractitioner] = useState("");
  const [weekStart, setWeekStart] = useState<Date | null>(null);
  const [selected, setSelected] = useState<string | null>(null);

  // The API computes "now" with the configured clock (demo = 2026-12-01), so
  // the first range-less call anchors the initial week to real clinic data
  // instead of the browser's wall clock.
  const anchor = useQuery({
    queryKey: ["agenda", "anchor", branch, practitioner],
    queryFn: () => api.appointments({ branch: branch || undefined, practitioner: practitioner || undefined }),
  });
  useEffect(() => {
    if (weekStart !== null || anchor.data === undefined) return;
    const first = anchor.data[0];
    // eslint-disable-next-line react-hooks/set-state-in-effect -- anchor the demo clock from server data once
    setWeekStart(startOfWeek(first ? first.start_at : new Date().toISOString()));
  }, [anchor.data, weekStart]);

  const from = weekStart ? isoFor(weekStart) : "";
  const to = weekStart ? isoFor(addDays(weekStart, 6), true) : "";
  const query = useAgenda(
    {
      from,
      to,
      branch: branch || undefined,
      practitioner: practitioner || undefined,
    },
    weekStart !== null,
  );

  const appointments = useMemo(() => query.data ?? [], [query.data]);
  const selectedAppointment = appointments.find((item) => item.id === selected) ?? null;

  const gridRows: GridAppointment[] = useMemo(
    () =>
      appointments.map((appointment: Appointment) => ({
        id: appointment.id,
        start_at: appointment.start_at,
        end_at: appointment.end_at,
        title: appointment.patient_name ?? shortId(appointment.patient_id),
        subtitle: `${serviceLabel(appointment.service_code)} · ${practitionerLabel(appointment.practitioner_id)}`,
        status: appointment.status,
      })),
    [appointments],
  );

  const moveWeek = (direction: number) => {
    setWeekStart((current) => (current ? addDays(current, direction * 7) : current));
    setSelected(null);
  };

  const today = () => {
    setWeekStart(startOfWeek(new Date().toISOString()));
    setSelected(null);
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="flex min-h-14 flex-wrap items-center justify-between gap-3 border-b border-border px-6 py-2">
        <div>
          <h1 className="type-h1">{t("agenda.title")}</h1>
          <p className="type-small text-muted">{t("agenda.subtitle")}</p>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <div className="w-40">
            <Select
              label={t("agenda.branch")}
              value={branch || "all"}
              onValueChange={(value) => setBranch(value === "all" ? "" : value)}
              options={[
                { value: "all", label: t("agenda.allBranches") },
                { value: "URD", label: t("agenda.branchURD") },
                { value: "SAM", label: t("agenda.branchSAM") },
              ]}
            />
          </div>
          <div className="w-44">
            <Select
              label={t("agenda.practitioner")}
              value={practitioner || "all"}
              onValueChange={(value) => setPractitioner(value === "all" ? "" : value)}
              options={[
                { value: "all", label: t("agenda.allPractitioners") },
                { value: "D01", label: t("agenda.d01") },
                { value: "D02", label: t("agenda.d02") },
                { value: "D03", label: t("agenda.d03") },
                { value: "D04", label: t("agenda.d04") },
                { value: "D05", label: t("agenda.d05") },
              ]}
            />
          </div>
        </div>
      </header>

      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-6 py-2">
        <div className="flex items-center gap-1">
          <Button size="sm" variant="ghost" onClick={() => moveWeek(-1)}>
            {t("agenda.previousWeek")}
          </Button>
          <Button size="sm" variant="secondary" onClick={today}>
            {t("agenda.today")}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => moveWeek(1)}>
            {t("agenda.nextWeek")}
          </Button>
        </div>
        <p className="type-small tabular text-muted">
          {weekStart
            ? t("agenda.weekRange", {
                from: formatDate(isoFor(weekStart)),
                to: formatDate(isoFor(addDays(weekStart, 5))),
              })
            : t("agenda.loading")}
        </p>
        <div className="flex flex-wrap items-center gap-2">
          {[
            { status: "scheduled", label: t("agenda.statusScheduled") },
            { status: "completed", label: t("agenda.statusCompleted") },
            { status: "cancelled", label: t("agenda.statusCancelled") },
            { status: "no_show", label: t("agenda.statusNoShow") },
          ].map((entry) => (
            <span key={entry.status} className="flex items-center gap-1 type-caption text-muted">
              <Badge tone={statusTone(entry.status)}>{entry.label}</Badge>
            </span>
          ))}
        </div>
      </div>

      <div className="flex min-h-0 flex-1 flex-col gap-3 p-6">
        {anchor.isError ? (
          <ErrorBanner
            message={t("agenda.error")}
            retryLabel={t("states.retry")}
            onRetry={() => void anchor.refetch()}
          />
        ) : anchor.isLoading || weekStart === null || query.isLoading ? (
          <Skeleton rows={6} />
        ) : query.isError ? (
          <ErrorBanner
            message={t("agenda.error")}
            retryLabel={t("states.retry")}
            onRetry={() => void query.refetch()}
          />
        ) : gridRows.length === 0 ? (
          <div className="flex flex-1 items-center justify-center rounded-md border border-border bg-surface">
            <EmptyState title={t("agenda.empty")} icon={<CalendarDays />} />
          </div>
        ) : (
          <WeekGrid
            weekStart={weekStart ?? new Date()}
            appointments={gridRows}
            dayLabels={DAYS}
            onSelect={setSelected}
            openLabel={(appointment) =>
              t("agenda.openDetail", {
                service: appointment.subtitle ?? appointment.title,
                patient: appointment.title,
              })
            }
          />
        )}
      </div>

      <Drawer
        open={selectedAppointment !== null}
        onOpenChange={(open) => {
          if (!open) setSelected(null);
        }}
        title={t("agenda.detailTitle")}
        closeLabel={t("actions.close")}
        footer={
          selectedAppointment?.created_by_call_id ? (
            <Button
              variant="secondary"
              onClick={() => navigate(`/llamadas/${selectedAppointment.created_by_call_id}`)}
            >
              {t("agenda.viewCall")}
            </Button>
          ) : null
        }
      >
        {selectedAppointment ? (
          <dl className="grid grid-cols-[130px_1fr] gap-x-3 gap-y-2 type-small">
            <dt className="text-muted">{t("agenda.patient")}</dt>
            <dd>{selectedAppointment.patient_name ?? shortId(selectedAppointment.patient_id)}</dd>
            <dt className="text-muted">{t("agenda.service")}</dt>
            <dd>{serviceLabel(selectedAppointment.service_code)}</dd>
            <dt className="text-muted">{t("agenda.practitionerLabel")}</dt>
            <dd>{practitionerLabel(selectedAppointment.practitioner_id)}</dd>
            <dt className="text-muted">{t("agenda.branchLabel")}</dt>
            <dd>{branchLabel(selectedAppointment.branch)}</dd>
            <dt className="text-muted">{t("agenda.start")}</dt>
            <dd className="tabular">
              {formatDate(selectedAppointment.start_at)} · {formatTime(selectedAppointment.start_at)}
            </dd>
            <dt className="text-muted">{t("agenda.end")}</dt>
            <dd className="tabular">{formatTime(selectedAppointment.end_at)}</dd>
            <dt className="text-muted">{t("agenda.status")}</dt>
            <dd>
              <Badge tone={statusTone(selectedAppointment.status)}>
                {statusLabel(selectedAppointment.status)}
              </Badge>
            </dd>
            {selectedAppointment.created_by_call_id ? (
              <>
                <dt className="text-muted">{t("agenda.createdByCall")}</dt>
                <dd><IdValue value={selectedAppointment.created_by_call_id} /></dd>
              </>
            ) : null}
          </dl>
        ) : null}
      </Drawer>
    </div>
  );
}
