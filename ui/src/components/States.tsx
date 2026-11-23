import clsx from "clsx";
import { AlertTriangle, Inbox, RefreshCw, WifiOff } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "./Button";

export function Skeleton({ rows = 3, className }: { rows?: number; className?: string }) {
  return (
    <div className={clsx("flex flex-col gap-2", className)} aria-busy="true" aria-live="polite">
      {Array.from({ length: rows }, (_, index) => (
        <div
          key={index}
          className="h-11 rounded-sm bg-surface-2 motion-safe:animate-pulse"
          aria-hidden="true"
        />
      ))}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
  icon,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
  icon?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-10 text-center">
      <span className="text-muted [&>svg]:h-12 [&>svg]:w-12" aria-hidden="true">
        {icon ?? <Inbox />}
      </span>
      <div>
        <p className="type-h3">{title}</p>
        {description ? <p className="mt-1 type-small text-muted">{description}</p> : null}
      </div>
      {action}
    </div>
  );
}

export function ErrorBanner({
  message,
  onRetry,
  retryLabel,
}: {
  message: string;
  onRetry?: () => void;
  retryLabel: string;
}) {
  return (
    <div
      role="alert"
      className="flex items-center justify-between gap-3 rounded-md border border-danger/40 bg-danger-soft px-4 py-3 text-danger-fg"
    >
      <p className="flex items-center gap-2 type-small">
        <AlertTriangle className="h-4 w-4" aria-hidden="true" />
        {message}
      </p>
      {onRetry ? (
        <Button size="sm" variant="secondary" icon={<RefreshCw className="h-3.5 w-3.5" />} onClick={onRetry}>
          {retryLabel}
        </Button>
      ) : null}
    </div>
  );
}

export function OfflineBanner({
  message,
  linkLabel,
  href = "/ajustes",
}: {
  message: string;
  linkLabel: string;
  href?: string;
}) {
  return (
    <div
      role="status"
      className="flex items-center gap-2 rounded-md border border-warning/40 bg-warning-soft px-4 py-2 type-small text-warning-fg"
    >
      <WifiOff className="h-4 w-4" aria-hidden="true" />
      <span>{message}</span>
      <a href={href} className="font-medium underline underline-offset-2">
        {linkLabel}
      </a>
    </div>
  );
}
