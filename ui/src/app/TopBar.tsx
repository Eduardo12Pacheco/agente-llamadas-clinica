import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, LogOut, Moon, Search, Settings, Sun } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { Badge } from "../components/Badge";
import { Button } from "../components/Button";
import { Logo } from "../components/Logo";
import { t } from "../i18n/t";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { currentTheme, toggleTheme } from "../lib/theme";

function isMac(): boolean {
  if (typeof navigator === "undefined") return false;
  return /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent);
}

function sttProvider(detail: string): string {
  const normalized = detail.toLowerCase();
  if (normalized.includes("fake") || normalized.includes("demo") || normalized.includes("script")) {
    return t("topbar.providerDemo");
  }
  return t("topbar.providerWhisper");
}

function ttsProvider(detail: string): string {
  const normalized = detail.toLowerCase();
  if (normalized.includes("fake") || normalized.includes("demo") || normalized.includes("script")) {
    return t("topbar.providerDemo");
  }
  return t("topbar.providerPiper");
}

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
  const stt = sttProvider(ready.data?.stt.detail || "fake");
  const voice = ttsProvider(ready.data?.tts.detail || "fake");
  const demo = Boolean(settings.data?.values.synthetic_data);
  const initial = (user?.username ?? "").slice(0, 1).toUpperCase();
  const kbd = isMac() ? t("topbar.kbdMac") : t("topbar.kbd");

  return (
    <header className="flex h-14 w-full shrink-0 items-center gap-4 border-b border-border bg-surface px-4">
      <div className="flex shrink-0 items-center">
        <Logo />
        <span className="ml-2.5 type-h3">{t("topbar.brand")}</span>
        <span className="ml-2 type-body text-muted">{t("topbar.product")}</span>
      </div>
      {/* DESIGN §10 asks for an absolutely window-centred trigger. With the two
          mandated voice pills the right cluster crosses the window centre, so an
          absolutely centred trigger would overlap it at 1280–1440. The trigger
          stays centred in the remaining middle region and caps at 420 px. */}
      <div className="flex min-w-0 flex-1 justify-center">
        <button
          type="button"
          onClick={onOpenPalette}
          aria-label={t("topbar.searchAria")}
          className="flex h-9 w-full min-w-0 max-w-[420px] items-center gap-2 rounded-sm border border-border bg-surface-2 px-3 type-small text-subtle hover:border-accent"
        >
          <Search className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span className="truncate">{t("topbar.search")}</span>
          <kbd className="ml-auto shrink-0 rounded-sm border border-border px-1.5 type-caption">{kbd}</kbd>
        </button>
      </div>
      <div className="ml-auto flex shrink-0 items-center gap-2">
        {llmOk ? (
          <span
            data-testid="topbar-model"
            className="inline-flex h-6 items-center gap-1 whitespace-nowrap rounded-pill bg-success-soft px-2 type-caption text-success-fg"
          >
            <span
              data-testid="model-status-dot"
              aria-hidden="true"
              className="h-2 w-2 rounded-pill bg-success"
            />
            {fake ? t("topbar.modelFake") : t("topbar.modelOk", { model })}
          </span>
        ) : (
          <a href="/ajustes" data-testid="topbar-model" className="rounded-pill">
            <span className="inline-flex h-6 items-center gap-1 whitespace-nowrap rounded-pill bg-danger-soft px-2 type-caption text-danger-fg">
              <span
                data-testid="model-status-dot"
                aria-hidden="true"
                className="h-2 w-2 rounded-pill bg-danger"
              />
              {t("topbar.modelDown")}
            </span>
          </a>
        )}
        <span data-testid="topbar-voice-stt">
          <Badge tone="neutral">{t("topbar.stt", { provider: stt })}</Badge>
        </span>
        <span data-testid="topbar-voice-tts">
          <Badge tone="neutral">{t("topbar.voice", { provider: voice })}</Badge>
        </span>
        {demo ? (
          <span data-testid="topbar-demo">
            <Badge tone="accent">{t("topbar.demo")}</Badge>
          </span>
        ) : null}
        <span data-testid="topbar-theme">
          <Button
            size="sm"
            variant="ghost"
            iconOnly
            aria-label={t("topbar.themeToggle")}
            tooltip={t("topbar.themeToggle")}
            icon={
              currentTheme() === "dark" ? (
                <Sun className="h-[18px] w-[18px]" />
              ) : (
                <Moon className="h-[18px] w-[18px]" />
              )
            }
            onClick={() => toggleTheme()}
          />
        </span>
        <span data-testid="topbar-user">
          <DropdownMenu.Root>
            <DropdownMenu.Trigger asChild>
              <button
                type="button"
                aria-label={t("topbar.userMenu")}
                className="flex h-9 items-center gap-1.5 rounded-sm px-1 hover:bg-surface-2 focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]"
              >
                <span
                  data-testid="user-initial"
                  aria-hidden="true"
                  className="inline-flex h-7 w-7 items-center justify-center rounded-pill bg-accent-soft type-caption text-accent"
                >
                  {initial}
                </span>
                <span className="type-body text-text">{user?.username}</span>
                <ChevronDown className="h-4 w-4 text-muted" aria-hidden="true" />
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
        </span>
      </div>
    </header>
  );
}
