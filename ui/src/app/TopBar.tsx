import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { useQuery } from "@tanstack/react-query";
import { LogOut, Moon, Search, Settings, Sun } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { Avatar } from "../components/Avatar";
import { Badge } from "../components/Badge";
import { Button } from "../components/Button";
import { Logo } from "../components/Logo";
import { t } from "../i18n/t";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { currentTheme, toggleTheme } from "../lib/theme";

export function TopBar({ onOpenPalette }: { onOpenPalette: () => void }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const ready = useQuery({ queryKey: ["ready"], queryFn: api.ready });
  const settings = useQuery({ queryKey: ["settings-summary"], queryFn: api.settings });
  const llmOk = ready.data?.llm.ok ?? false;
  const configuredModel = settings.data?.values.llm_model;
  const configuredProvider = settings.data?.values.llm_provider;
  const provider =
    typeof configuredProvider === "string" && configuredProvider ? configuredProvider : null;
  const detail = ready.data?.llm.detail ?? "";
  const fake = provider === "fake" || /fake/i.test(detail);
  const model =
    typeof configuredModel === "string" && configuredModel
      ? configuredModel
      : "qwen2.5:7b-instruct";
  const stt = ready.data?.stt.detail || "fake";
  const voice = ready.data?.tts.detail || "fake";
  const demo = Boolean(settings.data?.values.synthetic_data);

  return (
    <header className="flex h-14 shrink-0 items-center gap-4 border-b border-border bg-surface px-4">
      <div className="flex min-w-0 items-center gap-2">
        <Logo />
        <span className="type-h3">{t("topbar.brand")}</span>
        <span className="type-small text-muted">{t("topbar.product")}</span>
      </div>
      <button
        type="button"
        onClick={onOpenPalette}
        aria-label={t("topbar.searchAria")}
        className="mx-auto flex h-9 w-full max-w-md items-center gap-2 rounded-sm border border-border bg-surface-2 px-3 type-small text-subtle hover:border-accent"
      >
        <Search className="h-4 w-4" aria-hidden="true" />
        <span>{t("topbar.search")}</span>
        <kbd className="ml-auto rounded-sm border border-border px-1.5 type-caption">⌘K</kbd>
      </button>
      <div className="ml-auto flex items-center gap-2">
        {llmOk ? (
          <Badge
            tone="success"
            icon={
              <span
                data-testid="model-status-dot"
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-pill bg-success"
              />
            }
          >
            {fake ? t("topbar.modelFake") : t("topbar.modelOk", { model })}
          </Badge>
        ) : (
          <a href="/ajustes" className="rounded-pill">
            <Badge
              tone="danger"
              icon={
                <span
                  data-testid="model-status-dot"
                  aria-hidden="true"
                  className="h-1.5 w-1.5 rounded-pill bg-danger"
                />
              }
            >
              {t("topbar.modelDown")}
            </Badge>
          </a>
        )}
        <Badge tone="neutral">{t("topbar.stt", { model: stt })}</Badge>
        <Badge tone="neutral">{t("topbar.voice", { voice })}</Badge>
        {demo ? <Badge tone="accent">{t("topbar.demo")}</Badge> : null}
        <Button
          size="sm"
          variant="ghost"
          iconOnly
          aria-label={t("topbar.themeToggle")}
          tooltip={t("topbar.themeToggle")}
          icon={currentTheme() === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          onClick={() => toggleTheme()}
        />
        <DropdownMenu.Root>
          <DropdownMenu.Trigger asChild>
            <button type="button" aria-label={t("topbar.userMenu")} className="rounded-pill">
              <Avatar name={user?.username ?? ""} size="sm" />
            </button>
          </DropdownMenu.Trigger>
          <DropdownMenu.Portal>
            <DropdownMenu.Content
              align="end"
              sideOffset={6}
              className="z-50 min-w-44 rounded-sm border border-border bg-surface p-1 shadow-pop"
            >
              <DropdownMenu.Label className="px-2 py-1 type-caption text-subtle">
                {user?.username} · {user?.role}
              </DropdownMenu.Label>
              <DropdownMenu.Item
                onSelect={() => navigate("/ajustes")}
                className="flex h-8 cursor-pointer items-center gap-2 rounded-sm px-2 type-small outline-none data-[highlighted]:bg-surface-2"
              >
                <Settings className="h-4 w-4" aria-hidden="true" />
                {t("topbar.settings")}
              </DropdownMenu.Item>
              <DropdownMenu.Item
                onSelect={() => void logout()}
                className="flex h-8 cursor-pointer items-center gap-2 rounded-sm px-2 type-small outline-none data-[highlighted]:bg-surface-2"
              >
                <LogOut className="h-4 w-4" aria-hidden="true" />
                {t("topbar.logout")}
              </DropdownMenu.Item>
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        </DropdownMenu.Root>
      </div>
    </header>
  );
}
