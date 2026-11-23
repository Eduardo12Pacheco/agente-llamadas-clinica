import clsx from "clsx";

export function LiveDot({ active = true, label }: { active?: boolean; label: string }) {
  return (
    <span
      className={clsx(
        "inline-block h-2 w-2 rounded-pill",
        active ? "bg-success motion-safe:animate-pulse" : "bg-subtle",
      )}
      role="img"
      aria-label={label}
      title={label}
    />
  );
}
