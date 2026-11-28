import { ScrollText, ShieldAlert, ShieldCheck } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { Drawer } from "../../components/Drawer";
import { Input } from "../../components/Input";
import { Select } from "../../components/Select";
import { EmptyState, ErrorBanner, Skeleton } from "../../components/States";
import { t } from "../../i18n/t";
import { api, type AuditRow } from "../../lib/api";
import { shortId } from "../../lib/format";
import { useListNavigation } from "../../lib/keys";
import { actorLabel, eventLabel } from "../../lib/labels";
import { queryKeys } from "../../lib/query";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

const ROW_HEIGHT = 44;
const OVERSCAN = 4;
const VIEWPORT = 520;
const EVENTS = [
  "identity.verified",
  "identity.failed",
  "identity.locked",
  "policy.tool_blocked",
  "policy.blocked_output",
  "policy.allowed",
  "policy.needs_identity",
  "policy.needs_confirmation",
  "policy.needs_approval",
  "policy.invalid_args",
  "policy.untrusted_arg",
  "policy.unknown_arg",
  "policy.locked",
  "policy.rate_limited",
  "guardrail.triggered",
  "tool.executed",
  "tool.failed",
  "booking.created",
  "booking.rescheduled",
  "booking.cancelled",
  "approval.requested",
  "approval.decided",
  "approval.expired",
  "handoff.created",
  "call.started",
  "call.ended",
  "patient.registered",
  "privacy.erased",
  "privacy.recording_erased",
  "privacy.recording_purged",
  "recording.accessed",
  "sip.transfer",
  "data.seeded",
  "settings.changed",
  "user.login",
  "user.login_failed",
];

export function AuditPage() {
  const client = useQueryClient();
  const [event, setEvent] = useState("");
  const [actor, setActor] = useState("");
  const [callId, setCallId] = useState("");
  const [scrollTop, setScrollTop] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const listRef = useRef<HTMLDivElement | null>(null);

  const filters = { event: event || undefined, actor: actor || undefined, call_id: callId || undefined, limit: 1000 };
  const audit = useQuery({
    queryKey: queryKeys.audit(filters),
    queryFn: () => api.audit(filters),
  });
  const chain = useQuery({
    queryKey: queryKeys.auditVerify,
    queryFn: () => api.verifyAudit(),
  });
  const verify = useMutation({
    mutationFn: () => api.verifyAudit(),
    onSuccess: (data) => client.setQueryData(queryKeys.auditVerify, data),
  });

  const rows = useMemo(() => audit.data ?? [], [audit.data]);
  const start = Math.max(0, Math.floor(scrollTop / ROW_HEIGHT) - OVERSCAN);
  const end = Math.min(rows.length, start + Math.ceil(VIEWPORT / ROW_HEIGHT) + OVERSCAN * 2);
  const visible = rows.slice(start, end);
  const selectedRow = rows.find((row) => String(row.seq) === selected) ?? null;

  useListNavigation({
    ids: rows.map((row) => String(row.seq)),
    selected,
    onSelect: setSelected,
    enabled: rows.length > 0,
  });

  const chainOk = chain.data?.ok ?? true;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="flex min-h-14 items-center justify-between gap-4 border-b border-border px-6 py-2">
        <h1 className="type-h1">{t("audit.title")}</h1>
        <a
          href={api.auditExportUrl()}
          className="inline-flex h-9 items-center rounded-sm border border-border bg-surface px-3 type-small hover:bg-surface-2"
        >
          {t("audit.exportCsv")}
        </a>
      </header>
      <div className="scroll-pane flex min-h-0 flex-1 flex-col gap-4 p-6">
        <Card
          title={
            <span className="flex items-center gap-2">
              {chainOk ? (
                <ShieldCheck className="h-4 w-4 text-success" aria-hidden="true" />
              ) : (
                <ShieldAlert className="h-4 w-4 text-danger" aria-hidden="true" />
              )}
              {chain.data
                ? chainOk
                  ? t("audit.chainOk", { count: chain.data.count })
                  : t("audit.chainBad", { seq: chain.data.first_bad_seq ?? 0 })
                : t("audit.verifying")}
            </span>
          }
          action={
            <Button
              size="sm"
              variant="ghost"
              loading={verify.isPending}
              onClick={() => verify.mutate()}
            >
              {verify.isPending ? t("audit.verifying") : t("audit.verifyAgain")}
            </Button>
          }
        >
          {chain.isError ? (
            <ErrorBanner message={t("audit.verifyError")} onRetry={() => void chain.refetch()} retryLabel={t("states.retry")} />
          ) : (
            <div className="flex items-center gap-2">
              <Badge tone={chainOk ? "success" : "danger"}>
                {chainOk ? t("audit.chainOk", { count: chain.data?.count ?? 0 }) : t("audit.chainBad", { seq: chain.data?.first_bad_seq ?? 0 })}
              </Badge>
            </div>
          )}
        </Card>

        <div className="flex flex-wrap items-end gap-3">
          <div className="w-56">
            <Select
              label={t("audit.eventFilter")}
              value={event || "all"}
              onValueChange={(value) => {
                setEvent(value === "all" ? "" : value);
                setScrollTop(0);
              }}
              options={[
                { value: "all", label: t("audit.allEvents") },
                ...EVENTS.map((name) => ({ value: name, label: `${eventLabel(name)} · ${name}` })),
              ]}
            />
          </div>
          <div className="w-44">
            <Input
              label={t("audit.actorFilter")}
              value={actor}
              onChange={(change) => {
                setActor(change.target.value);
                setScrollTop(0);
              }}
            />
          </div>
          <div className="w-52">
            <Input
              label={t("audit.callFilter")}
              value={callId}
              onChange={(change) => {
                setCallId(change.target.value);
                setScrollTop(0);
              }}
            />
          </div>
        </div>

        {audit.isLoading ? (
          <Skeleton rows={6} />
        ) : audit.isError ? (
          <ErrorBanner message={t("audit.error")} onRetry={() => void audit.refetch()} retryLabel={t("states.retry")} />
        ) : rows.length === 0 ? (
          <div className="flex flex-1 items-center justify-center">
            <EmptyState title={t("audit.empty")} icon={<ScrollText />} />
          </div>
        ) : (
          <div
            ref={listRef}
            className="overflow-auto rounded-md border border-border bg-surface"
            style={{ height: VIEWPORT }}
            onScroll={(event_) => setScrollTop(event_.currentTarget.scrollTop)}
          >
            <table className="w-full border-collapse text-left">
              <caption className="sr-only">{t("audit.title")}</caption>
              <thead className="sticky top-0 z-10 bg-surface">
                <tr className="border-b border-border">
                  {[t("audit.time"), t("audit.actor"), t("audit.event"), t("audit.call"), t("audit.hash")].map(
                    (header) => (
                      <th key={header} scope="col" className="type-section-label h-9 px-4 font-medium">
                        {header}
                      </th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody>
                <tr style={{ height: start * ROW_HEIGHT }} aria-hidden="true">
                  <td colSpan={5} />
                </tr>
                {visible.map((row: AuditRow) => (
                  <tr
                    key={row.seq}
                    tabIndex={0}
                    aria-selected={selected === String(row.seq) || undefined}
                    onClick={() => setSelected(String(row.seq))}
                    onKeyDown={(event_) => {
                      if (event_.key === "Enter" || event_.key === " ") {
                        event_.preventDefault();
                        setSelected(String(row.seq));
                      }
                    }}
                    className="h-11 cursor-pointer border-b border-border last:border-b-0 hover:bg-surface-2 aria-selected:bg-accent-soft"
                  >
                    <td className="px-4 type-caption tabular text-subtle">{new Date(row.ts).toLocaleString("es-EC")}</td>
                    <td className="px-4 type-small" title={row.actor}>
                      {actorLabel(row.actor)}
                    </td>
                    <td className="px-4 type-small">
                      <span className="block">{eventLabel(row.event)}</span>
                      <span className="mono type-caption text-subtle">{row.event}</span>
                    </td>
                    <td className="px-4 type-small mono" title={row.call_id ?? undefined}>
                      {row.call_id ? shortId(row.call_id) : "—"}
                    </td>
                    <td className="px-4 type-small mono">{row.hash_short}</td>
                  </tr>
                ))}
                <tr style={{ height: Math.max(0, (rows.length - end) * ROW_HEIGHT) }} aria-hidden="true">
                  <td colSpan={5} />
                </tr>
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Drawer
        open={selectedRow !== null}
        onOpenChange={(open) => {
          if (!open) setSelected(null);
        }}
        title={selectedRow ? eventLabel(selectedRow.event) : t("audit.payload")}
        closeLabel={t("actions.close")}
      >
        {selectedRow ? (
          <dl className="grid grid-cols-[110px_1fr] gap-x-3 gap-y-2 type-small">
            <dt className="text-muted">{t("audit.time")}</dt>
            <dd className="tabular">{new Date(selectedRow.ts).toLocaleString("es-EC")}</dd>
            <dt className="text-muted">{t("audit.actor")}</dt>
            <dd>
              {actorLabel(selectedRow.actor)}{" "}
              <span className="mono type-caption text-subtle">{selectedRow.actor}</span>
            </dd>
            <dt className="text-muted">{t("audit.event")}</dt>
            <dd>
              <span className="block">{eventLabel(selectedRow.event)}</span>
              <span className="mono type-caption text-subtle">{selectedRow.event}</span>
            </dd>
            <dt className="text-muted">{t("audit.call")}</dt>
            <dd className="mono" title={selectedRow.call_id ?? undefined}>
              {selectedRow.call_id ? shortId(selectedRow.call_id) : "—"}
            </dd>
            <dt className="text-muted">{t("audit.hash")}</dt>
            <dd className="mono">{selectedRow.hash_short}</dd>
          </dl>
        ) : null}
        <pre className="mono mt-4 overflow-auto rounded-sm border border-border bg-surface-2 p-2">
          {JSON.stringify(selectedRow?.payload ?? {}, null, 2)}
        </pre>
      </Drawer>
    </div>
  );
}
