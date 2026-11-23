import clsx from "clsx";
import { useId, type TextareaHTMLAttributes } from "react";

export interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: string;
  helper?: string;
  error?: string;
}

export function Textarea({ label, helper, error, id, className, ...rest }: TextareaProps) {
  const generated = useId();
  const textareaId = id ?? generated;
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={textareaId} className="type-small text-muted">
        {label}
      </label>
      <textarea
        id={textareaId}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${textareaId}-error` : helper ? `${textareaId}-helper` : undefined}
        className={clsx(
          "min-h-[72px] w-full resize-y rounded-sm border bg-surface px-3 py-2 type-body text-text",
          "focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
          error ? "border-danger" : "border-border",
          className,
        )}
        {...rest}
      />
      {error ? (
        <p id={`${textareaId}-error`} className="type-caption text-danger-fg">
          {error}
        </p>
      ) : helper ? (
        <p id={`${textareaId}-helper`} className="type-caption text-subtle">
          {helper}
        </p>
      ) : null}
    </div>
  );
}
