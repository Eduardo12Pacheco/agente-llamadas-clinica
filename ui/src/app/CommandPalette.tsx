import { Command } from "cmdk";
import {
  Activity,
  CalendarDays,
  FlaskConical,
  Mic,
  Moon,
  PhoneCall,
  ScrollText,
  Settings,
  ShieldCheck,
} from "lucide-react";
import { useNavigate } from "react-router-dom";
import { t, type MessageKey } from "../i18n/t";
import { useAuth } from "../lib/auth";
import { useCommandShortcut } from "../lib/keys";
import { toggleTheme } from "../lib/theme";

const ROUTES: Array<{ to: string; key: MessageKey; icon: typeof PhoneCall }> = [
  { to: "/llamadas", key: "nav.calls", icon: PhoneCall },
  { to: "/simulador", key: "nav.simulator", icon: Mic },
  { to: "/aprobaciones", key: "nav.approvals", icon: ShieldCheck },
  { to: "/agenda", key: "nav.agenda", icon: CalendarDays },
  { to: "/auditoria", key: "nav.audit", icon: ScrollText },
  { to: "/trazas", key: "nav.traces", icon: Activity },
  { to: "/evaluacion", key: "nav.evaluation", icon: FlaskConical },
  { to: "/ajustes", key: "nav.settings", icon: Settings },
];

export function CommandPalette({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const navigate = useNavigate();
  const { logout } = useAuth();
  useCommandShortcut(() => onOpenChange(true));

  const go = (path: string) => {
    onOpenChange(false);
    void navigate(path);
  };

  return (
    <Command.Dialog
      open={open}
      onOpenChange={onOpenChange}
      label={t("command.title")}
      aria-label={t("command.title")}
      contentClassName="fixed left-1/2 top-24 z-50 w-[calc(100%-32px)] max-w-[560px] -translate-x-1/2 overflow-hidden rounded-lg border border-border bg-surface shadow-pop"
      overlayClassName="fixed inset-0 z-40 bg-black/30"
    >
      <Command.Input
        autoFocus
        placeholder={t("command.placeholder")}
        aria-label={t("command.placeholder")}
        className="h-12 w-full border-b border-border bg-surface px-4 type-body outline-none"
      />
      <Command.List className="max-h-80 overflow-auto p-2">
        <Command.Empty className="px-3 py-6 text-center type-small text-muted">
          {t("command.empty")}
        </Command.Empty>
        <Command.Group heading={t("command.groupRoutes")}>
          {ROUTES.map((entry) => {
            const Icon = entry.icon;
            return (
              <Command.Item
                key={entry.to}
                value={t(entry.key)}
                onSelect={() => go(entry.to)}
                className="flex h-9 cursor-pointer items-center gap-2 rounded-sm px-2 type-small aria-selected:bg-accent-soft"
              >
                <Icon className="h-4 w-4" aria-hidden="true" />
                {t(entry.key)}
              </Command.Item>
            );
          })}
        </Command.Group>
        <Command.Group heading={t("command.groupActions")}>
          <Command.Item
            value={t("command.toggleTheme")}
            onSelect={() => {
              toggleTheme();
              onOpenChange(false);
            }}
            className="flex h-9 cursor-pointer items-center gap-2 rounded-sm px-2 type-small aria-selected:bg-accent-soft"
          >
            <Moon className="h-4 w-4" aria-hidden="true" />
            {t("command.toggleTheme")}
          </Command.Item>
          <Command.Item
            value={t("command.logout")}
            onSelect={() => {
              onOpenChange(false);
              void logout();
            }}
            className="flex h-9 cursor-pointer items-center gap-2 rounded-sm px-2 type-small aria-selected:bg-accent-soft"
          >
            {t("command.logout")}
          </Command.Item>
        </Command.Group>
      </Command.List>
    </Command.Dialog>
  );
}
