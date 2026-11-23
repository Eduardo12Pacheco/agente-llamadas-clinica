import type { ReactNode } from "react";

export function StatCard({
  label,
  value,
  hint,
  icon,
}: {
  label: ReactNode;
  value: ReactNode;
  hint?: ReactNode;
  icon?: ReactNode;
}) {
  return (
    <div className="rounded-md border border-border bg-surface p-4 shadow-card">
      <div className="flex items-center justify-between gap-2">
        <span className="type-section-label">{label}</span>
        {icon ? <span className="text-muted">{icon}</span> : null}
      </div>
      <p className="mt-2 type-display tabular">{value}</p>
      {hint ? <p className="type-caption text-subtle">{hint}</p> : null}
    </div>
  );
}
