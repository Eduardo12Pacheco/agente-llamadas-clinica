import { Lock } from "lucide-react";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Tooltip as ChartTooltip, XAxis, YAxis } from "recharts";
import { Badge, ClassificationBadge, StatusBadge } from "../../components/Badge";
import { Card } from "../../components/Card";
import { EmptyState, Skeleton } from "../../components/States";
import { Tabs } from "../../components/Tabs";
import { t } from "../../i18n/t";
import { formatTime } from "../../lib/format";
import { eventLabel } from "../../lib/labels";
import type { CallDetail, Patient } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { usePatient } from "./useCalls";
import { VerificationPanel } from "./VerificationPanel";

function percentile(values: number[], p: number): number | null {
  if (values.length === 0) return null;
  const ordered = [...values].sort((a, b) => a - b);
  const index = Math.min(ordered.length - 1, Math.max(0, Math.ceil((p / 100) * ordered.length) - 1));
  return Math.round(ordered[index] as number);
}

function Field({ label, value }: { label: string; value: string | null | undefined }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="type-caption text-subtle">{label}</span>
      <span className="type-small">{value ?? "—"}</span>
    </div>
  );
}

function PatientTab({
  call,
  patient,
  loading,
  clinicalAllowed,
}: {
  call: CallDetail;
  patient: Patient | undefined;
  loading: boolean;
  clinicalAllowed: boolean;
}) {
  if (!call.verified) return <VerificationPanel identity={call.identity} />;
  if (loading) return <Skeleton rows={5} />;
  if (!patient) return <EmptyState title={t("calls.patientEmpty")} />;
  return (
    <div className="flex flex-col gap-4">
      <Card title={t("calls.contextPatient")}>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t("calls.patientName")} value={patient.full_name} />
          <Field label={t("calls.patientCedula")} value={patient.cedula} />
          <Field label={t("calls.patientBirthDate")} value={patient.birth_date} />
          <Field label={t("calls.patientPhone")} value={patient.phone} />
          <Field label={t("calls.patientEmail")} value={patient.email} />
          <Field label={t("calls.patientBranch")} value={patient.preferred_branch} />
          <Field label={t("calls.patientInsurer")} value={patient.insurer} />
        </div>
      </Card>
      <Card title={t("calls.clinicalTitle")} action={<ClassificationBadge level="P3" />}>
        {!clinicalAllowed ? (
          <p className="flex items-center gap-2 type-small text-muted">
            <Lock className="h-4 w-4" aria-hidden="true" />
            {t("calls.clinicalLocked")}
          </p>
        ) : patient.clinical ? (
          <div className="flex flex-col gap-3">
            <Field label={t("calls.allergies")} value={patient.clinical.allergies} />
            <Field label={t("calls.treatmentPlan")} value={patient.clinical.treatment_plan} />
            <Field label={t("calls.notes")} value={patient.clinical.notes} />
            <Field label={t("calls.lastDiagnosis")} value={patient.clinical.last_diagnosis} />
          </div>
        ) : (
          <EmptyState title={t("calls.clinicalEmpty")} />
        )}
      </Card>
    </div>
  );
}

function AgentTab({ call }: { call: CallDetail }) {
  const agentTurns = call.turns.filter((turn) => turn.role === "agent");
  const stages: Array<[string, Array<number | null>]> = [
    ["Endpoint", agentTurns.map((turn) => turn.endpoint_ms)],
    ["STT", agentTurns.map((turn) => turn.stt_ms)],
    ["LLM", agentTurns.map((turn) => turn.llm_total_ms)],
    ["TTS", agentTurns.map((turn) => turn.tts_first_chunk_ms)],
    ["1.er audio", agentTurns.map((turn) => turn.first_audio_ms)],
  ];
  const chartData = agentTurns.map((turn) => ({
    name: `T${turn.idx}`,
    STT: turn.stt_ms ?? 0,
    LLM: turn.llm_total_ms ?? 0,
    TTS: turn.tts_first_chunk_ms ?? 0,
  }));
  const tools = call.events.filter((event) => event.type === "tool.call" || event.type === "policy.decision").slice(-5);
  return (
    <div className="flex flex-col gap-4">
      <Card title={t("calls.contextAgent")}>
        <div className="flex flex-col gap-3">
          <Field label={t("calls.identityState")} value={call.verified ? t("calls.verified") : t("calls.unverified")} />
          <div className="flex flex-col gap-1">
            <span className="type-caption text-subtle">{t("calls.lastToolCalls")}</span>
            {tools.length === 0 ? (
              <p className="type-small text-muted">{t("calls.noToolCalls")}</p>
            ) : (
              <ul className="flex flex-col gap-1">
                {tools.map((event) => (
                  <li key={event.id} className="flex items-center justify-between gap-2 type-small">
                    <span className="min-w-0 truncate" title={eventLabel(event.type)}>
                      {eventLabel(event.type)}
                    </span>
                    <Badge tone="neutral">{formatTime(event.ts)}</Badge>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </Card>
      <Card title={t("calls.latencyTable")}>
        {agentTurns.length === 0 ? (
          <p className="type-small text-muted">{t("calls.noLatency")}</p>
        ) : (
          <div className="flex flex-col gap-3">
            <table className="w-full type-caption">
              <thead>
                <tr className="text-left text-subtle">
                  <th className="py-1">{t("calls.stage")}</th>
                  <th className="py-1 text-right">{t("calls.p50")}</th>
                  <th className="py-1 text-right">{t("calls.p95")}</th>
                </tr>
              </thead>
              <tbody>
                {stages.map(([name, values]) => {
                  const present = values.filter((value): value is number => value !== null);
                  return (
                    <tr key={name}>
                      <td className="py-0.5">{name}</td>
                      <td className="py-0.5 text-right tabular">{percentile(present, 50) ?? "—"}</td>
                      <td className="py-0.5 text-right tabular">{percentile(present, 95) ?? "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <div aria-label={t("calls.latency")} role="img">
              <BarChart width={280} height={150} data={chartData} margin={{ top: 4, right: 4, bottom: 0, left: -20 }}>
                <CartesianGrid stroke="var(--border)" vertical={false} />
                <XAxis dataKey="name" tick={{ fontSize: 10 }} stroke="var(--text-subtle)" />
                <YAxis tick={{ fontSize: 10 }} stroke="var(--text-subtle)" />
                <ChartTooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)" }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="STT" stackId="latency" fill="var(--info)" />
                <Bar dataKey="LLM" stackId="latency" fill="var(--accent)" />
                <Bar dataKey="TTS" stackId="latency" fill="var(--warning)" />
              </BarChart>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}

function TicketTab({ call }: { call: CallDetail }) {
  if (!call.ticket) return <EmptyState title={t("calls.ticketEmpty")} />;
  return (
    <Card title={t("calls.ticket")}>
      <div className="flex flex-col gap-3">
        <div className="flex items-center gap-2">
          <StatusBadge status={call.ticket.status === "open" ? "pending_approval" : call.ticket.status} />
          <Badge tone={call.ticket.priority === "urgent" ? "danger" : "neutral"}>{call.ticket.priority}</Badge>
        </div>
        <Field label={t("calls.ticketReason")} value={call.ticket.reason} />
        <Field label={t("calls.ticketSummary")} value={call.ticket.summary} />
      </div>
    </Card>
  );
}

export function ContextPane({ call }: { call: CallDetail | null }) {
  const { user } = useAuth();
  const [tab, setTab] = useState("patient");
  const clinicalAllowed = Boolean(user && ["clinician", "admin"].includes(user.role));
  const patient = usePatient(call?.verified ? call.patient_id : null, clinicalAllowed);

  if (!call) return <EmptyState title={t("calls.selectCall")} />;

  return (
    <Tabs
      label={t("calls.contextPatient")}
      value={tab}
      onValueChange={setTab}
      items={[
        {
          value: "patient",
          label: t("calls.contextPatient"),
          content: (
            <PatientTab
              call={call}
              patient={patient.data}
              loading={patient.isLoading}
              clinicalAllowed={clinicalAllowed}
            />
          ),
        },
        { value: "agent", label: t("calls.contextAgent"), content: <AgentTab call={call} /> },
        { value: "ticket", label: t("calls.contextTicket"), content: <TicketTab call={call} /> },
      ]}
    />
  );
}
