import clsx from "clsx";
import type { ReactNode } from "react";

export function ScrollPane({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return <div className={clsx("scroll-pane min-h-0 flex-1", className)}>{children}</div>;
}
