import type { ReactNode } from "react";

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="flex min-h-14 items-center justify-between gap-4 border-b border-border px-6 py-2">
      <div className="min-w-0">
        <h1 className="type-h1 truncate">{title}</h1>
        {subtitle ? <p className="type-small text-muted">{subtitle}</p> : null}
      </div>
      {actions ? <div className="flex shrink-0 items-center gap-2">{actions}</div> : null}
    </header>
  );
}
