import clsx from "clsx";
import type { ReactNode } from "react";

export function Card({
  title,
  action,
  children,
  footer,
  className,
}: {
  title?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  className?: string;
}) {
  return (
    <section className={clsx("rounded-md border border-border bg-surface shadow-card", className)}>
      {title || action ? (
        <header className="flex items-center justify-between gap-3 border-b border-border px-4 py-3">
          {title ? <h2 className="type-h3">{title}</h2> : <span />}
          {action ? <div className="flex items-center gap-2">{action}</div> : null}
        </header>
      ) : null}
      <div className="p-4">{children}</div>
      {footer ? <footer className="border-t border-border px-4 py-3">{footer}</footer> : null}
    </section>
  );
}
