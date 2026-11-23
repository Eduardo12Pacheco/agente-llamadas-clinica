import * as RadixSwitch from "@radix-ui/react-switch";
import { useId } from "react";

export function Switch({
  label,
  checked,
  onCheckedChange,
  disabled,
}: {
  label: string;
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
  disabled?: boolean;
}) {
  const id = useId();
  return (
    <div className="flex items-center gap-2">
      <RadixSwitch.Root
        id={id}
        checked={checked}
        onCheckedChange={onCheckedChange}
        disabled={disabled}
        className="relative h-5 w-9 rounded-pill border border-border bg-surface-2 data-[state=checked]:border-accent data-[state=checked]:bg-accent disabled:opacity-50"
      >
        <RadixSwitch.Thumb className="block h-4 w-4 translate-x-0.5 rounded-pill bg-surface shadow-card transition-transform data-[state=checked]:translate-x-4 data-[state=checked]:bg-accent-fg" />
      </RadixSwitch.Root>
      <label htmlFor={id} className="type-small text-text">
        {label}
      </label>
    </div>
  );
}
