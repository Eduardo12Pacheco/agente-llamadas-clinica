import * as RadixSelect from "@radix-ui/react-select";
import clsx from "clsx";
import { Check, ChevronDown } from "lucide-react";
import { useId } from "react";

export interface SelectOption {
  value: string;
  label: string;
  disabled?: boolean;
}

export interface SelectProps {
  label: string;
  value: string;
  onValueChange: (value: string) => void;
  options: SelectOption[];
  placeholder?: string;
  disabled?: boolean;
  helper?: string;
  error?: string;
  className?: string;
}

export function Select({
  label,
  value,
  onValueChange,
  options,
  placeholder,
  disabled,
  helper,
  error,
  className,
}: SelectProps) {
  const id = useId();
  const selected = options.find((option) => option.value === value);
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="type-small text-muted">
        {label}
      </label>
      <RadixSelect.Root value={value} onValueChange={onValueChange} disabled={disabled}>
        <RadixSelect.Trigger
          id={id}
          aria-label={label}
          className={clsx(
            "inline-flex h-9 w-full items-center justify-between gap-2 rounded-sm border bg-surface px-3 type-body text-text",
            "focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
            error ? "border-danger" : "border-border",
            disabled && "opacity-50",
            className,
          )}
        >
          <RadixSelect.Value placeholder={placeholder ?? label}>
            {selected?.label}
          </RadixSelect.Value>
          <RadixSelect.Icon>
            <ChevronDown className="h-4 w-4 text-muted" aria-hidden="true" />
          </RadixSelect.Icon>
        </RadixSelect.Trigger>
        <RadixSelect.Portal>
          <RadixSelect.Content
            position="popper"
            sideOffset={4}
            className="z-50 max-h-72 overflow-hidden rounded-sm border border-border bg-surface shadow-pop"
          >
            <RadixSelect.Viewport className="p-1">
              {options.map((option) => (
                <RadixSelect.Item
                  key={option.value}
                  value={option.value}
                  disabled={option.disabled}
                  className="flex h-8 cursor-default items-center justify-between gap-2 rounded-sm px-2 type-small text-text outline-none data-[highlighted]:bg-surface-2"
                >
                  <RadixSelect.ItemText>{option.label}</RadixSelect.ItemText>
                  <RadixSelect.ItemIndicator>
                    <Check className="h-4 w-4 text-accent" aria-hidden="true" />
                  </RadixSelect.ItemIndicator>
                </RadixSelect.Item>
              ))}
            </RadixSelect.Viewport>
          </RadixSelect.Content>
        </RadixSelect.Portal>
      </RadixSelect.Root>
      {error ? (
        <p className="type-caption text-danger-fg">{error}</p>
      ) : helper ? (
        <p className="type-caption text-subtle">{helper}</p>
      ) : null}
    </div>
  );
}
