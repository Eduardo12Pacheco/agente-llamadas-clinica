import { Copy } from "lucide-react";
import { t } from "../i18n/t";
import { shortId } from "../lib/format";
import { useToast } from "./Toast";

export function CopyButton({ value, className }: { value: string; className?: string }) {
  const toast = useToast();
  const copy = async () => {
    try {
      await navigator.clipboard?.writeText(value);
      toast.push(t("actions.copied"));
    } catch {
      // Clipboard access is unavailable (for example in an insecure context).
    }
  };
  return (
    <button
      type="button"
      onClick={() => void copy()}
      aria-label={t("actions.copyId", { id: value })}
      title={t("actions.copyId", { id: value })}
      className={
        className ??
        "inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-sm text-muted hover:bg-surface-2 focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]"
      }
    >
      <Copy className="h-3 w-3" aria-hidden="true" />
    </button>
  );
}

export function IdValue({
  value,
  className,
}: {
  value: string | null | undefined;
  className?: string;
}) {
  if (!value) return <span className="text-muted">—</span>;

  return (
    <span className={`inline-flex min-w-0 items-center gap-1 ${className ?? ""}`}>
      <span className="mono truncate" title={value}>
        {shortId(value)}
      </span>
      <CopyButton value={value} />
    </span>
  );
}
