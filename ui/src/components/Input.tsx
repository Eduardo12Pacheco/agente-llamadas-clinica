import clsx from "clsx";
import { useId, type InputHTMLAttributes } from "react";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  helper?: string;
  error?: string;
}

export function Input({ label, helper, error, id, className, ...rest }: InputProps) {
  const generated = useId();
  const inputId = id ?? generated;
  const describedBy = error ? `${inputId}-error` : helper ? `${inputId}-helper` : undefined;
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={inputId} className="type-small text-muted">
        {label}
      </label>
      <input
        id={inputId}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={clsx(
          "h-9 w-full rounded-sm border bg-surface px-3 type-body text-text placeholder:text-subtle",
          "focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
          error ? "border-danger" : "border-border",
          className,
        )}
        {...rest}
      />
      {error ? (
        <p id={`${inputId}-error`} className="type-caption text-danger-fg">
          {error}
        </p>
      ) : helper ? (
        <p id={`${inputId}-helper`} className="type-caption text-subtle">
          {helper}
        </p>
      ) : null}
    </div>
  );
}
