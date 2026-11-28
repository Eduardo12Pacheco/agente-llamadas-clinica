import clsx from "clsx";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { t } from "../i18n/t";
import { formatMs } from "../lib/format";

export interface TraceSpan {
  name: string;
  duration_ms: number;
  status?: "ok" | "error";
  detail?: unknown;
}

export function TraceTimeline({ spans }: { spans: TraceSpan[] }) {
  const max = Math.max(1, ...spans.map((span) => span.duration_ms));
  return (
    <ol className="flex flex-col gap-2">
      {spans.map((span, index) => (
        <li key={`${span.name}-${index}`} className="flex flex-col gap-1">
          <div className="flex items-center gap-2">
            {span.status === "error" ? (
              <AlertCircle className="h-4 w-4 text-danger" aria-hidden="true" />
            ) : (
              <CheckCircle2 className="h-4 w-4 text-success" aria-hidden="true" />
            )}
            <span className="type-small">{span.name}</span>
            <span className="ml-auto type-caption tabular text-subtle">{formatMs(span.duration_ms)}</span>
          </div>
          <div className="h-1.5 rounded-pill bg-surface-2" aria-hidden="true">
            {span.duration_ms > 0 ? (
              <div
                data-testid="span-bar"
                className={clsx("h-full rounded-pill", span.status === "error" ? "bg-danger" : "bg-accent")}
                style={{ width: `${Math.max(2, (span.duration_ms / max) * 100)}%` }}
              />
            ) : null}
          </div>
          {span.detail !== undefined ? (
            <details className="mt-1">
              <summary
                data-testid="span-json-toggle"
                aria-label={t("actions.jsonFor", { name: span.name })}
                className="cursor-pointer type-caption text-subtle"
              >
                {t("actions.json")}
              </summary>
              <pre className="mono mt-1 max-h-48 overflow-auto rounded-sm border border-border bg-surface-2 p-2">
                {JSON.stringify(span.detail, null, 2)}
              </pre>
            </details>
          ) : null}
        </li>
      ))}
    </ol>
  );
}
