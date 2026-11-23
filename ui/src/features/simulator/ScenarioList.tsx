import { Play } from "lucide-react";
import type { SimScenario } from "../../lib/api";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { Badge } from "../../components/Badge";
import { EmptyState, ErrorBanner, Skeleton } from "../../components/States";
import { t } from "../../i18n/t";

export function ScenarioList({
  scenarios,
  loading,
  error,
  playingId,
  onPlay,
  onRetry,
}: {
  scenarios: SimScenario[];
  loading: boolean;
  error: boolean;
  playingId: string | null;
  onPlay: (scenario: SimScenario) => void;
  onRetry: () => void;
}) {
  return (
    <div className="flex flex-col gap-3">
      <Card title={t("sim.scenarios")}>
        {loading ? (
          <Skeleton rows={5} />
        ) : error ? (
          <ErrorBanner message={t("sim.scenariosError")} onRetry={onRetry} retryLabel={t("states.retry")} />
        ) : scenarios.length === 0 ? (
          <EmptyState title={t("sim.scenariosEmpty")} />
        ) : (
          <ul className="flex flex-col gap-1">
            {scenarios.map((scenario) => {
              const playing = scenario.id === playingId;
              return (
                <li
                  key={scenario.id}
                  className="flex items-start gap-2 rounded-sm px-2 py-2 hover:bg-surface-2"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <p className="truncate type-small font-medium" title={scenario.title}>{scenario.title}</p>
                      {playing ? <Badge tone="accent">{t("sim.scenarioRunning", { title: scenario.title })}</Badge> : null}
                    </div>
                    <p className="type-caption text-muted">{scenario.description}</p>
                  </div>
                  <Button
                    size="sm"
                    variant="ghost"
                    iconOnly
                    icon={<Play className="h-4 w-4" />}
                    aria-label={t("sim.playScenario")}
                    tooltip={t("sim.playScenario")}
                    disabled={playing}
                    onClick={() => onPlay(scenario)}
                  />
                </li>
              );
            })}
          </ul>
        )}
      </Card>
      <p className="px-1 type-caption text-subtle">{t("sim.scenariosNote")}</p>
    </div>
  );
}
