import clsx from "clsx";
import { Phone } from "lucide-react";
import { initials } from "../lib/format";

export function Avatar({
  name,
  size = "md",
}: {
  name: string | null | undefined;
  size?: "sm" | "md";
}) {
  const letters = initials(name);
  return (
    <span
      className={clsx(
        "inline-flex shrink-0 items-center justify-center rounded-pill bg-surface-2 type-caption text-muted",
        size === "sm" ? "h-7 w-7" : "h-9 w-9",
      )}
      aria-hidden="true"
    >
      {letters ? letters : <Phone className="h-4 w-4" />}
    </span>
  );
}
