import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Lock, Phone, Save, Volume2 } from "lucide-react";
import { useState } from "react";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { Dialog } from "../../components/Dialog";
import { Input } from "../../components/Input";
import { Select } from "../../components/Select";
import { ErrorBanner, Skeleton } from "../../components/States";
import { Switch } from "../../components/Switch";
import { Table } from "../../components/Table";
import { useToast } from "../../components/Toast";
import { t } from "../../i18n/t";
import { api, type PolicyTool } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { riskLabel, toolLabel } from "../../lib/labels";
import { useEventStream } from "../../lib/sse";

function text(values: Record<string, unknown>, key: string, fallback = ""): string {
  const value = values[key];
  return typeof value === "string" ? value : fallback;
}

function flag(values: Record<string, unknown>, key: string): boolean {
  return values[key] === true;
}

function numeric(values: Record<string, unknown>, key: string, fallback: number): number {
  const value = values[key];
  return typeof value === "number" ? value : fallback;
}

export function SettingsPage() {
  const { user } = useAuth();
  const toast = useToast();
  const client = useQueryClient();
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api.settings() });
  const policy = useQuery({ queryKey: ["policy", "tools"], queryFn: () => api.policyTools() });
  const sip = useQuery({
    queryKey: ["sip", "status"],
    queryFn: () => api.sipStatus(),
    refetchInterval: 10_000,
  });
  const { events } = useEventStream();

  const [overrides, setOverrides] = useState<Record<string, unknown>>({});
  const [openaiKey, setOpenaiKey] = useState("");
  const [previewText, setPreviewText] = useState("Hola, ¿en qué le puedo ayudar?");
  const [eraseTarget, setEraseTarget] = useState("");
  const [eraseTyped, setEraseTyped] = useState("");
  const [eraseOpen, setEraseOpen] = useState(false);
  const [testResult, setTestResult] = useState<string | null>(null);

  const isAdmin = user?.role === "admin";
  const values = { ...(settings.data?.values ?? {}), ...overrides };

  const save = useMutation({
    mutationFn: () => api.updateSettings(overrides),
    onSuccess: () => {
      setOverrides({});
      toast.push(t("settings.saved"));
      void client.invalidateQueries({ queryKey: ["settings"] });
      void client.invalidateQueries({ queryKey: ["ready"] });
    },
  });

  const saveKey = useMutation({
    mutationFn: () => api.setOpenAiKey(openaiKey),
    onSuccess: () => {
      setOpenaiKey("");
      toast.push(t("settings.saved"));
      void client.invalidateQueries({ queryKey: ["settings"] });
    },
  });

  const test = useMutation({
    mutationFn: () => api.testLlm(),
    onSuccess: (result) =>
      setTestResult(result.ok ? t("settings.testOk") : t("settings.testFail", { detail: result.detail })),
    onError: () => setTestResult(t("settings.testFail", { detail: "error" })),
  });

  const download = useMutation({
    mutationFn: (model: string) => api.downloadStt(model),
    onSuccess: () => toast.push(t("settings.downloading")),
  });

  const preview = useMutation({
    mutationFn: () => api.previewTts(previewText.slice(0, 160)),
    onSuccess: (blob) => {
      try {
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        void audio.play().catch(() => undefined);
        window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
      } catch {
        toast.push(t("settings.previewError"));
      }
    },
    onError: () => toast.push(t("settings.previewError")),
  });

  const seed = useMutation({
    mutationFn: () => api.seedData(),
    onSuccess: (result) => {
      toast.push(t("settings.seedDone", { patients: result.patients, appointments: result.appointments }));
      void client.invalidateQueries({ queryKey: ["appointments"] });
    },
  });

  const erase = useMutation({
    mutationFn: () => api.erasePatient(eraseTarget.trim()),
    onSuccess: () => {
      setEraseOpen(false);
      setEraseTarget("");
      setEraseTyped("");
      toast.push(t("settings.eraseDone"));
    },
  });

  const sttDownload = events.find((event) => "stt_download" in event.data);
  const downloadProgress = sttDownload ? Number(sttDownload.data.progress ?? 0) : null;
  const configured = settings.data?.secrets.openai?.configured ?? false;
  const selectedVoice = (settings.data?.voices ?? []).find(
    (voice) => voice.name === text(values, "tts_voice", "es_ES-davefx-medium"),
  );
  const licence = typeof selectedVoice?.license === "string" ? selectedVoice.license : "CC0";
  const version = typeof values.version === "string" ? values.version : "0.1.0";
  const setValue = (key: string, value: unknown) =>
    setOverrides((current) => ({ ...current, [key]: value }));

  const adminDisabled = !isAdmin;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="flex min-h-14 items-center justify-between gap-4 border-b border-border px-6 py-2">
        <div>
          <h1 className="type-h1">{t("settings.title")}</h1>
          {!isAdmin ? <p className="type-small text-muted">{t("settings.adminHint")}</p> : null}
        </div>
        <Button
          variant="primary"
          icon={<Save className="h-3.5 w-3.5" />}
          disabled={adminDisabled || Object.keys(overrides).length === 0}
          loading={save.isPending}
          tooltip={adminDisabled ? t("settings.readOnly") : undefined}
          onClick={() => save.mutate()}
        >
          {save.isPending ? t("settings.saving") : t("settings.save")}
        </Button>
      </header>

      <div className="scroll-pane min-h-0 flex-1 p-6">
        {settings.isLoading ? (
          <Skeleton rows={8} />
        ) : settings.isError ? (
          <ErrorBanner
            message={t("states.errorTitle")}
            onRetry={() => void settings.refetch()}
            retryLabel={t("states.retry")}
          />
        ) : (
          <div className="mx-auto flex max-w-4xl flex-col gap-6">
            {save.isError ? (
              <ErrorBanner message={t("settings.saveError")} retryLabel={t("states.retry")} />
            ) : null}

            <Card title={t("settings.modelTitle")}>
              <div className="grid gap-4 md:grid-cols-2">
                <Select
                  label={t("settings.provider")}
                  value={text(values, "llm_provider", "ollama")}
                  disabled={adminDisabled}
                  onValueChange={(value) => setValue("llm_provider", value)}
                  options={[
                    { value: "ollama", label: "Ollama" },
                    { value: "openai", label: "OpenAI" },
                    { value: "fake", label: t("settings.providerDemo") },
                  ]}
                />
                <Input
                  label={t("settings.model")}
                  value={text(values, "llm_model")}
                  disabled={adminDisabled}
                  onChange={(event) => setValue("llm_model", event.target.value)}
                />
              </div>
              <div className="mt-4 flex flex-wrap items-center gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  loading={test.isPending}
                  disabled={adminDisabled}
                  onClick={() => test.mutate()}
                >
                  {test.isPending ? t("settings.testing") : t("settings.test")}
                </Button>
                {testResult ? <span className="type-small text-muted">{testResult}</span> : null}
              </div>
              <div className="mt-4 grid gap-2 md:grid-cols-[1fr_auto] md:items-end">
                <Input
                  label={t("settings.openaiKey")}
                  type="password"
                  autoComplete="off"
                  placeholder={t("settings.openaiKeyPlaceholder")}
                  value={openaiKey}
                  disabled={adminDisabled}
                  helper={t("settings.openaiHelp")}
                  onChange={(event) => setOpenaiKey(event.target.value)}
                />
                <div className="flex items-center gap-2">
                  <Badge tone={configured ? "success" : "neutral"}>
                    {configured ? t("settings.openaiConfigured") : t("settings.openaiNotConfigured")}
                  </Badge>
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={adminDisabled || !openaiKey}
                    onClick={() => saveKey.mutate()}
                  >
                    {t("actions.save")}
                  </Button>
                </div>
              </div>
            </Card>

            <Card title={t("settings.voiceTitle")}>
              <div className="grid gap-4 md:grid-cols-2">
                <div>
                  <Select
                    label={t("settings.sttModel")}
                    value={text(values, "stt_model", "small")}
                    disabled={adminDisabled}
                    onValueChange={(value) => setValue("stt_model", value)}
                    options={(settings.data?.stt_models ?? []).map((model) => {
                      const name = String(model.name);
                      const installed = model.installed === true;
                      return {
                        value: name,
                        label: `${name}${installed ? ` · ${t("settings.installed")}` : ` · ${t("settings.notInstalled")}`}`,
                      };
                    })}
                  />
                  <div className="mt-2 flex items-center gap-2">
                    <Button
                      size="sm"
                      variant="secondary"
                      icon={<Download className="h-3.5 w-3.5" />}
                      disabled={adminDisabled || download.isPending}
                      onClick={() => download.mutate(text(values, "stt_model", "small"))}
                    >
                      {download.isPending ? t("settings.downloading") : t("settings.download")}
                    </Button>
                    {downloadProgress !== null ? (
                      <span className="type-caption text-subtle">{downloadProgress}%</span>
                    ) : null}
                  </div>
                </div>
                <Select
                  label={t("settings.voice")}
                  value={text(values, "tts_voice", "es_ES-davefx-medium")}
                  disabled={adminDisabled}
                  onValueChange={(value) => setValue("tts_voice", value)}
                  options={(settings.data?.voices ?? []).map((voice) => ({
                    value: String(voice.name),
                    label: String(voice.name),
                  }))}
                  helper={t("settings.licenceNote", { license: licence })}
                />
              </div>
              <div className="mt-4 flex flex-wrap items-end gap-3">
                <label className="flex flex-col gap-1.5 type-small text-muted">
                  {t("settings.speed")}
                  <input
                    type="range"
                    min={0.8}
                    max={1.3}
                    step={0.05}
                    value={numeric(values, "tts_length_scale", 1)}
                    disabled={adminDisabled}
                    onChange={(event) => setValue("tts_length_scale", Number(event.target.value))}
                    className="h-9 w-48 accent-[var(--accent)]"
                  />
                </label>
                <Input
                  label={t("settings.preview")}
                  value={previewText}
                  maxLength={160}
                  onChange={(event) => setPreviewText(event.target.value)}
                  className="w-72"
                />
                <Button
                  size="sm"
                  variant="secondary"
                  icon={<Volume2 className="h-3.5 w-3.5" />}
                  loading={preview.isPending}
                  onClick={() => preview.mutate()}
                >
                  {preview.isPending ? t("settings.previewing") : t("settings.preview")}
                </Button>
              </div>
            </Card>

            <Card title={t("settings.audioTitle")}>
              <div className="grid gap-4 md:grid-cols-2">
                <div>
                  <p className="type-section-label">{t("settings.inputs")}</p>
                  <ul className="mt-1 flex flex-col gap-1 type-small">
                    {(settings.data?.devices.inputs ?? []).length === 0 ? (
                      <li className="text-muted">{t("settings.noDevices")}</li>
                    ) : (
                      (settings.data?.devices.inputs ?? []).map((device) => (
                        <li key={String(device.index)} className="flex items-center gap-2">
                          {String(device.name)}
                          {device.default === true ? <Badge tone="accent">{t("settings.defaultDevice")}</Badge> : null}
                        </li>
                      ))
                    )}
                  </ul>
                </div>
                <div>
                  <p className="type-section-label">{t("settings.outputs")}</p>
                  <ul className="mt-1 flex flex-col gap-1 type-small">
                    {(settings.data?.devices.outputs ?? []).length === 0 ? (
                      <li className="text-muted">{t("settings.noDevices")}</li>
                    ) : (
                      (settings.data?.devices.outputs ?? []).map((device) => (
                        <li key={String(device.index)} className="flex items-center gap-2">
                          {String(device.name)}
                          {device.default === true ? <Badge tone="accent">{t("settings.defaultDevice")}</Badge> : null}
                        </li>
                      ))
                    )}
                  </ul>
                </div>
              </div>
              <div className="mt-4 grid gap-4 md:grid-cols-2">
                <Switch
                  label={t("settings.bargeIn")}
                  checked={flag(values, "barge_in")}
                  disabled={adminDisabled}
                  onCheckedChange={(checked) => setValue("barge_in", checked)}
                />
                <Input
                  label={t("settings.silenceTimeout")}
                  type="number"
                  min={1}
                  max={60}
                  value={numeric(values, "no_speech_timeout_s", 8)}
                  disabled={adminDisabled}
                  onChange={(event) => setValue("no_speech_timeout_s", Number(event.target.value))}
                />
              </div>
            </Card>

            <Card title={t("settings.telephoneTitle")}>
              {sip.isLoading ? (
                <Skeleton rows={2} />
              ) : sip.isError ? (
                <ErrorBanner message={t("states.errorTitle")} onRetry={() => void sip.refetch()} retryLabel={t("states.retry")} />
              ) : sip.data ? (
                <dl className="grid grid-cols-[190px_1fr] gap-x-3 gap-y-2 type-small">
                  <dt className="text-muted">{t("settings.sipEnabled")}</dt>
                  <dd>{sip.data.enabled ? t("settings.yes") : t("settings.disabled")}</dd>
                  <dt className="text-muted">{t("settings.audiosocket")}</dt>
                  <dd>
                    <Badge tone={sip.data.audiosocket_listening ? "success" : "neutral"}>
                      {sip.data.audiosocket_listening ? t("settings.listening") : t("settings.notListening")}
                    </Badge>
                  </dd>
                  <dt className="text-muted">{t("settings.ami")}</dt>
                  <dd>
                    <Badge tone={sip.data.ami_ok ? "success" : "neutral"}>
                      {sip.data.ami_ok ? t("settings.online") : t("settings.offline")}
                    </Badge>
                  </dd>
                  {["100", "300"].map((endpoint) => (
                    <div key={endpoint} className="contents">
                      <dt className="text-muted">
                        {endpoint === "100" ? t("settings.endpoint100") : t("settings.endpoint300")}
                      </dt>
                      <dd>
                        <Badge tone={sip.data.endpoints[endpoint] === "online" ? "success" : "neutral"}>
                          {sip.data.endpoints[endpoint] === "online" ? t("settings.online") : t("settings.offline")}
                        </Badge>
                      </dd>
                    </div>
                  ))}
                  <dt className="text-muted">{t("settings.twilio")}</dt>
                  <dd>{flag(values, "twilio_enabled") ? t("settings.online") : t("settings.twilioDisabled")}</dd>
                </dl>
              ) : null}
            </Card>

            <Card title={t("settings.recordingTitle")}>
              <div className="grid gap-4 md:grid-cols-2">
                <Switch
                  label={t("settings.recordingEnabled")}
                  checked={flag(values, "recording_enabled")}
                  disabled={adminDisabled}
                  onCheckedChange={(checked) => setValue("recording_enabled", checked)}
                />
                <Input
                  label={t("settings.retention")}
                  type="number"
                  min={0}
                  max={3650}
                  value={numeric(values, "recording_retention_days", 30)}
                  disabled={adminDisabled}
                  onChange={(event) => setValue("recording_retention_days", Number(event.target.value))}
                />
              </div>
              <p className="mt-4 type-section-label">{t("settings.consentSentence")}</p>
              <p className="mt-1 rounded-sm bg-surface-2 p-2 type-small">{t("settings.consentText")}</p>
              <p className="mt-2 type-caption text-subtle">{t("settings.recordingOffDefault")}</p>
            </Card>

            <Card title={t("settings.policyTitle")}>
              <p className="mb-3 type-small text-muted">{t("settings.policyIntro")}</p>
              {policy.isLoading ? (
                <Skeleton rows={4} />
              ) : policy.isError ? (
                <ErrorBanner message={t("states.errorTitle")} onRetry={() => void policy.refetch()} retryLabel={t("states.retry")} />
              ) : (
                <Table<PolicyTool>
                  caption={t("settings.policyTitle")}
                  rows={policy.data ?? []}
                  getRowId={(row) => row.tool}
                  columns={[
                    {
                      key: "tool",
                      header: t("settings.tool"),
                      render: (row) => (
                        <span>
                          {toolLabel(row.tool)}{" "}
                          <span className="mono type-caption text-subtle">{row.tool}</span>
                        </span>
                      ),
                    },
                    {
                      key: "verified",
                      header: t("settings.verified"),
                      render: (row) => (row.requires_verified ? t("settings.yes") : t("settings.no")),
                    },
                    {
                      key: "risk",
                      header: t("settings.risk"),
                      render: (row) => (
                        <span>
                          {riskLabel(row.risk)}{" "}
                          <span className="mono type-caption text-subtle">{row.risk}</span>
                        </span>
                      ),
                    },
                    {
                      key: "approval",
                      header: t("settings.approval"),
                      render: (row) => (row.approval ? t("settings.yes") : t("settings.no")),
                    },
                    {
                      key: "readback",
                      header: t("settings.readback"),
                      render: (row) => (row.readback ? t("settings.yes") : t("settings.no")),
                    },
                  ]}
                />
              )}
            </Card>

            <Card title={t("settings.dataTitle")}>
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  loading={seed.isPending}
                  disabled={adminDisabled}
                  tooltip={adminDisabled ? t("settings.eraseAdminOnly") : undefined}
                  onClick={() => seed.mutate()}
                >
                  {seed.isPending ? t("settings.seeding") : t("settings.seed")}
                </Button>
                <a
                  href={api.auditExportUrl()}
                  className="inline-flex h-7 items-center rounded-sm border border-border bg-surface px-2.5 type-caption hover:bg-surface-2"
                >
                  {t("settings.export")}
                </a>
              </div>
              {isAdmin ? (
                <div className="mt-6 rounded-md border border-danger/40 p-3">
                  <p className="flex items-center gap-2 type-h3">
                    <Lock className="h-4 w-4 text-danger" aria-hidden="true" />
                    {t("settings.eraseTitle")}
                  </p>
                  <p className="mt-1 type-small text-muted">{t("settings.eraseDescription")}</p>
                  <div className="mt-3 flex flex-wrap items-end gap-2">
                    <Input
                      label={t("approvals.patient")}
                      placeholder={t("settings.erasePlaceholder")}
                      value={eraseTarget}
                      onChange={(event) => setEraseTarget(event.target.value)}
                      className="w-56"
                    />
                    <Button
                      size="sm"
                      variant="danger"
                      disabled={eraseTarget.trim().length === 0}
                      onClick={() => {
                        setEraseTyped("");
                        setEraseOpen(true);
                      }}
                    >
                      {t("settings.eraseConfirm")}
                    </Button>
                  </div>
                </div>
              ) : (
                <p className="mt-4 type-small text-muted">{t("settings.eraseAdminOnly")}</p>
              )}
            </Card>

            <Card title={t("settings.aboutTitle")}>
              <dl className="grid grid-cols-[160px_1fr] gap-x-3 gap-y-2 type-small">
                <dt className="text-muted">{t("settings.version")}</dt>
                <dd className="mono">{version}</dd>
                <dt className="text-muted">{t("settings.licence")}</dt>
                <dd>{t("settings.licenceName")}</dd>
                <dt className="text-muted">{t("settings.voiceCredit")}</dt>
                <dd>{t("settings.voiceCredit")}</dd>
                <dt className="text-muted">{t("settings.sipEnabled")}</dt>
                <dd className="flex items-center gap-1">
                  <Phone className="h-3.5 w-3.5" aria-hidden="true" />
                  {sip.data?.enabled ? t("settings.yes") : t("settings.no")}
                </dd>
              </dl>
              <p className="mt-4 type-caption text-subtle">{t("settings.footer")}</p>
            </Card>
          </div>
        )}
      </div>

      <Dialog
        open={eraseOpen}
        onOpenChange={setEraseOpen}
        title={t("settings.eraseTitle")}
        description={t("settings.eraseDescription")}
        closeLabel={t("actions.close")}
        actions={
          <>
            <Button variant="secondary" onClick={() => setEraseOpen(false)}>
              {t("actions.cancel")}
            </Button>
            <Button
              variant="danger"
              disabled={eraseTyped.trim() !== eraseTarget.trim() || eraseTyped.trim() === ""}
              loading={erase.isPending}
              onClick={() => erase.mutate()}
            >
              {t("settings.eraseConfirm")}
            </Button>
          </>
        }
      >
        <p className="mb-2 type-small">
          <span className="text-muted">{t("settings.erasePlaceholder")}: </span>
          <span className="mono">{eraseTarget.trim()}</span>
        </p>
        <Input
          label={t("settings.erasePlaceholder")}
          value={eraseTyped}
          onChange={(event) => setEraseTyped(event.target.value)}
        />
        {erase.isError ? (
          <p className="mt-2 type-caption text-danger-fg">{t("settings.eraseError")}</p>
        ) : null}
      </Dialog>
    </div>
  );
}
