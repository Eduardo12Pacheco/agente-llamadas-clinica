import { useEffect, useState } from "react";
import { Search } from "lucide-react";
import { Avatar } from "../../components/Avatar";
import { StatusBadge } from "../../components/Badge";
import { LiveDot } from "../../components/LiveDot";
import { Button } from "../../components/Button";
import { EmptyState, ErrorBanner, Skeleton } from "../../components/States";
import { t } from "../../i18n/t";
import type { CallSummary } from "../../lib/api";
import { formatElapsed, formatDuration, formatTime } from "../../lib/format";

export type CallTab = "live" | "history";
export type CallFilter = "all" | "bot" | "human" | "approval" | "locked";

const FILTERS: Array<{ value: CallFilter; label: string }> = [
  { value: "all", label: t("calls.filterAll") },
  { value: "bot", label: t("calls.filterBot") },
  { value: "human", label: t("calls.filterHuman") },
  { value: "approval", label: t("calls.filterApproval") },
  { value: "locked", label: t("calls.filterLocked") },
];

export function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active]);
  return now;
}

export function CallList({
  calls,
  selectedId,
  tab,
  filter,
  search,
  loading,
  error,
  onTab,
  onFilter,
  onSearch,
  onSelect,
  onRetry,
}: {
  calls: CallSummary[];
  selectedId: string | null;
  tab: CallTab;
  filter: CallFilter;
  search: string;
  loading: boolean;
  error: boolean;
  onTab: (tab: CallTab) => void;
  onFilter: (filter: CallFilter) => void;
  onSearch: (search: string) => void;
  onSelect: (id: string) => void;
  onRetry: () => void;
}) {
  const now = useNow(calls.some((call) => call.status === "active"));

  return (
    <div data-pane="call-list" className="flex min-h-0 w-full flex-col border-r border-border bg-surface">
      <header className="flex h-14 shrink-0 items-center gap-2 border-b border-border px-4">
        <h1 className="type-h2">{t("calls.title")}</h1>
        <div className="ml-auto flex rounded-sm border border-border p-0.5" role="tablist" aria-label={t("calls.title")}>
          {(["live", "history"] as const).map((value) => (
            <button
              key={value}
              type="button"
              role="tab"
              aria-selected={tab === value}
              onClick={() => onTab(value)}
              className={
                tab === value
                  ? "rounded-sm bg-accent px-2 py-1 type-caption text-accent-fg"
                  : "rounded-sm px-2 py-1 type-caption text-muted"
              }
            >
              {value === "live" ? t("calls.live") : t("calls.history")}
            </button>
          ))}
        </div>
      </header>
      <div className="flex shrink-0 flex-col gap-2 border-b border-border p-3">
        <div className="relative">
          <Search
            className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted"
            aria-hidden="true"
          />
          <label htmlFor="call-search" className="sr-only">
            {t("calls.searchAria")}
          </label>
          <input
            id="call-search"
            type="search"
            autoComplete="off"
            value={search}
            onChange={(event) => onSearch(event.target.value)}
            placeholder={t("calls.searchPlaceholder")}
            className="h-8 w-full rounded-sm border border-border bg-surface pl-8 pr-3 type-small text-text placeholder:text-subtle focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]"
          />
        </div>
        <div
          data-testid="call-filters"
          className="flex gap-1 overflow-x-auto pb-0.5"
          role="group"
          aria-label={t("calls.filterAll")}
        >
          {FILTERS.map((entry) => (
            <button
              key={entry.value}
              type="button"
              aria-pressed={filter === entry.value}
              onClick={() => onFilter(entry.value)}
              className={
                filter === entry.value
                  ? "shrink-0 whitespace-nowrap rounded-pill bg-accent-soft px-2 py-0.5 type-caption text-accent"
                  : "shrink-0 whitespace-nowrap rounded-pill px-2 py-0.5 type-caption text-muted hover:bg-surface-2"
              }
            >
              {entry.label}
            </button>
          ))}
        </div>
      </div>
      <div className="scroll-pane min-h-0 flex-1">
        {loading ? (
          <div className="p-3">
            <Skeleton rows={5} />
          </div>
        ) : error ? (
          <div className="p-3">
            <ErrorBanner message={t("calls.error")} retryLabel={t("states.retry")} onRetry={onRetry} />
          </div>
        ) : calls.length === 0 ? (
          <EmptyState
            title={tab === "live" ? t("calls.emptyLive") : t("calls.emptyHistory")}
            description={filter === "all" ? undefined : t("calls.emptyFiltered")}
            action={
              tab === "live" && filter === "all" ? (
                <a href="/simulador">
                  <Button variant="primary" size="sm">
                    {t("calls.emptyLiveAction")}
                  </Button>
                </a>
              ) : undefined
            }
          />
        ) : (
          <ul aria-label={t("calls.title")}>
            {calls.map((call) => {
              const active = call.status === "active";
              return (
                <li key={call.id}>
                  <button
                    type="button"
                    onClick={() => onSelect(call.id)}
                    aria-current={selectedId === call.id ? "true" : undefined}
                    className={
                      selectedId === call.id
                        ? "flex min-h-16 w-full items-center gap-3 border-b border-border bg-accent-soft px-3 py-2 text-left"
                        : "flex min-h-16 w-full items-center gap-3 border-b border-border px-3 py-2 text-left hover:bg-surface-2"
                    }
                  >
                    <Avatar name={call.patient_name} />
                    <span className="min-w-0 flex-1">
                      <span className="flex items-center gap-2">
                        <span className="truncate type-small font-medium" title={call.patient_name ?? t("calls.unknownCaller")}>
                          {call.patient_name ?? t("calls.unknownCaller")}
                        </span>
                        {active ? <LiveDot label={t("calls.liveNow")} /> : null}
                        <span className="ml-auto type-caption tabular text-subtle">
                          {active ? formatElapsed(call.started_at, now) : formatDuration(call.duration_ms)}
                        </span>
                      </span>
                      <span className="mt-1 flex items-center gap-2">
                        <StatusBadge status={call.status} />
                        <span className="truncate type-caption text-muted" title={call.last_text ?? "—"}>{call.last_text ?? "—"}</span>
                      </span>
                    </span>
                    <span className="sr-only">{formatTime(call.started_at)}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
