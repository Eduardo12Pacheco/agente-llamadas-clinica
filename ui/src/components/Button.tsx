import clsx from "clsx";
import { Loader2 } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode, Ref } from "react";
import { Tooltip } from "./Tooltip";

type Variant = "primary" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md" | "lg";

const variants: Record<Variant, string> = {
  primary:
    "bg-accent text-accent-fg hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed",
  secondary:
    "bg-surface text-text border border-border hover:bg-surface-2 disabled:opacity-50 disabled:cursor-not-allowed",
  ghost: "bg-transparent text-text hover:bg-surface-2 disabled:opacity-50 disabled:cursor-not-allowed",
  danger: "bg-danger text-white hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed",
};

const sizes: Record<Size, string> = {
  sm: "h-7 px-2.5 type-caption",
  md: "h-9 px-3 type-small",
  lg: "h-11 px-4 type-body",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  icon?: ReactNode;
  iconOnly?: boolean;
  tooltip?: ReactNode;
  ref?: Ref<HTMLButtonElement>;
}

export function Button({
  variant = "secondary",
  size = "md",
  loading = false,
  icon,
  iconOnly = false,
  tooltip,
  className,
  children,
  disabled,
  type = "button",
  ref,
  ...rest
}: ButtonProps) {
  const label = rest["aria-label"];
  if (import.meta.env.DEV && iconOnly && !label) {
    throw new Error("Icon-only buttons require an aria-label");
  }
  const button = (
    <button
      ref={ref}
      type={type}
      disabled={disabled || loading}
      data-variant={variant}
      aria-busy={loading || undefined}
      className={clsx(
        "relative inline-flex select-none items-center justify-center gap-2 rounded-sm transition-colors",
        "focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
        variants[variant],
        iconOnly ? "h-9 w-9 p-0" : sizes[size],
        className,
      )}
      {...rest}
    >
      {loading && (
        <span className="pointer-events-none absolute inset-0 flex items-center justify-center">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
        </span>
      )}
      <span className={clsx("inline-flex items-center gap-2", loading && "invisible")}>
        {icon}
        {!iconOnly && children}
      </span>
    </button>
  );
  if (iconOnly && !tooltip) return button;
  return <Tooltip content={tooltip}>{button}</Tooltip>;
}
