import clsx from "clsx";
import {
  Activity,
  CalendarDays,
  ChevronsLeft,
  ChevronsRight,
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
import { Tooltip } from "../components/Tooltip";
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
    const label = t(entry.labelKey);
    return (
      <Tooltip key={entry.to} content={label} side="right">
        <NavLink
          to={entry.to}
          className="relative flex h-11 w-full items-center hover:bg-surface-2"
        >
          {({ isActive }) => (
            <>
              {isActive ? (
                <span
                  data-testid="nav-active-bar"
                  className="absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-pill bg-accent"
                  aria-hidden="true"
                />
              ) : null}
              <span
                data-testid="nav-icon-area"
                className={clsx(
                  "relative flex h-10 w-10 shrink-0 items-center justify-center rounded-[8px]",
                  expanded ? "ml-3" : "mx-auto",
                  isActive ? "bg-accent-soft text-accent" : "text-muted",
                )}
              >
                <Icon className="h-5 w-5" aria-hidden="true" />
                {entry.to === "/aprobaciones" && pendingApprovals > 0 ? (
                  <span
                    data-testid="nav-approval-badge"
                    aria-label={t("approvals.pendingBadge", { count: pendingApprovals })}
                    className="absolute -right-1 -top-1 inline-flex h-4 min-w-4 items-center justify-center rounded-pill bg-warning-soft px-1 type-caption text-warning-fg"
                  >
                    {pendingApprovals}
                  </span>
                ) : null}
              </span>
              {expanded ? <span className="ml-2 truncate type-small">{label}</span> : null}
              {!expanded ? <span className="sr-only">{label}</span> : null}
            </>
          )}
        </NavLink>
      </Tooltip>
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
      <div className="flex flex-col">{PRIMARY.map(item)}</div>
      <div data-testid="nav-divider" className="mx-3 my-3 h-px bg-border" />
      <div className="flex flex-col">{SECONDARY.map(item)}</div>
      <div className="mt-auto flex justify-center px-2">
        <Button
          size="sm"
          variant="ghost"
          iconOnly
          aria-label={expanded ? t("nav.collapse") : t("nav.expand")}
          tooltip={expanded ? t("nav.collapse") : t("nav.expand")}
          icon={
            expanded ? (
              <ChevronsLeft className="h-[18px] w-[18px]" />
            ) : (
              <ChevronsRight className="h-[18px] w-[18px]" />
            )
          }
          onClick={toggle}
        />
      </div>
    </nav>
  );
}
