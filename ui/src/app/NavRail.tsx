import clsx from "clsx";
import {
  Activity,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  FlaskConical,
  Mic,
  PhoneCall,
  ScrollText,
  Settings,
  ShieldCheck,
} from "lucide-react";
import { useState } from "react";
import { NavLink } from "react-router-dom";
import { Button } from "../components/Button";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { t, type MessageKey } from "../i18n/t";

interface NavItem {
  to: string;
  labelKey: MessageKey;
  icon: typeof PhoneCall;
}

const PRIMARY: NavItem[] = [
  { to: "/llamadas", labelKey: "nav.calls", icon: PhoneCall },
  { to: "/simulador", labelKey: "nav.simulator", icon: Mic },
  { to: "/aprobaciones", labelKey: "nav.approvals", icon: ShieldCheck },
  { to: "/agenda", labelKey: "nav.agenda", icon: CalendarDays },
];

const SECONDARY: NavItem[] = [
  { to: "/auditoria", labelKey: "nav.audit", icon: ScrollText },
  { to: "/trazas", labelKey: "nav.traces", icon: Activity },
  { to: "/evaluacion", labelKey: "nav.evaluation", icon: FlaskConical },
  { to: "/ajustes", labelKey: "nav.settings", icon: Settings },
];

const STORAGE_KEY = "clinic-nav-expanded";

function readExpanded(): boolean {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

export function NavRail() {
  const [expanded, setExpanded] = useState(readExpanded);
  const approvals = useQuery({
    queryKey: ["approvals", "pending"],
    queryFn: () => api.approvals(),
    retry: false,
    staleTime: 15_000,
  });
  const pendingApprovals = approvals.data?.length ?? 0;

  const toggle = () => {
    const next = !expanded;
    setExpanded(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, String(next));
    } catch {
      // Storage may be unavailable; the rail still toggles for this session.
    }
  };

  const item = (entry: NavItem) => {
    const Icon = entry.icon;
    return (
      <NavLink
        key={entry.to}
        to={entry.to}
        className={({ isActive }) =>
          clsx(
            "relative flex h-10 items-center gap-3 rounded-sm px-3 type-small",
            "hover:bg-surface-2",
            isActive ? "bg-accent-soft text-accent" : "text-muted",
          )
        }
        title={expanded ? undefined : t(entry.labelKey)}
      >
        {({ isActive }) => (
          <>
            {isActive ? (
              <span className="absolute inset-y-2 left-0 w-[3px] rounded-pill bg-accent" aria-hidden="true" />
            ) : null}
            <span className="relative flex h-5 w-5 shrink-0 items-center justify-center">
              <Icon className="h-5 w-5" aria-hidden="true" />
              {entry.to === "/aprobaciones" && pendingApprovals > 0 ? (
                <span
                  data-testid="nav-approval-badge"
                  aria-label={t("approvals.pendingBadge", { count: pendingApprovals })}
                  className="absolute -right-2 -top-2 inline-flex h-5 min-w-5 items-center justify-center rounded-pill bg-warning-soft px-1 type-caption text-warning-fg"
                >
                  {pendingApprovals}
                </span>
              ) : null}
            </span>
            {expanded ? <span className="truncate">{t(entry.labelKey)}</span> : null}
            {!expanded ? <span className="sr-only">{t(entry.labelKey)}</span> : null}
          </>
        )}
      </NavLink>
    );
  };

  return (
    <nav
      aria-label={t("nav.ariaLabel")}
      className={clsx(
        "flex shrink-0 flex-col border-r border-border bg-surface py-3",
        expanded ? "w-[220px]" : "w-16",
      )}
    >
      <div className="flex flex-col gap-1 px-2">{PRIMARY.map(item)}</div>
      <div className="my-3 h-px bg-border" />
      <div className="flex flex-col gap-1 px-2">{SECONDARY.map(item)}</div>
      <div className="mt-auto flex px-2">
        <Button
          size="sm"
          variant="ghost"
          iconOnly
          aria-label={expanded ? t("nav.collapse") : t("nav.expand")}
          tooltip={expanded ? t("nav.collapse") : t("nav.expand")}
          icon={expanded ? <ChevronLeft className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
          onClick={toggle}
        />
      </div>
    </nav>
  );
}
