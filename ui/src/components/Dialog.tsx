import * as RadixDialog from "@radix-ui/react-dialog";
import type { ReactNode } from "react";

export function Dialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  actions,
  closeLabel,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children?: ReactNode;
  actions?: ReactNode;
  closeLabel: string;
}) {
  return (
    <RadixDialog.Root open={open} onOpenChange={onOpenChange}>
      <RadixDialog.Portal>
        <RadixDialog.Overlay className="fixed inset-0 z-40 bg-black/30" />
        <RadixDialog.Content
          onEscapeKeyDown={() => onOpenChange(false)}
          className="fixed left-1/2 top-1/2 z-50 w-[calc(100%-32px)] max-w-[560px] -translate-x-1/2 -translate-y-1/2 rounded-lg border border-border bg-surface p-6 shadow-pop"
        >
          <RadixDialog.Title className="type-h2">{title}</RadixDialog.Title>
          {description ? (
            <RadixDialog.Description className="mt-1 type-small text-muted">
              {description}
            </RadixDialog.Description>
          ) : null}
          <div className="mt-4">{children}</div>
          <div className="mt-6 flex items-center justify-end gap-2">
            <RadixDialog.Close asChild>
              <button type="button" className="sr-only">
                {closeLabel}
              </button>
            </RadixDialog.Close>
            {actions}
          </div>
        </RadixDialog.Content>
      </RadixDialog.Portal>
    </RadixDialog.Root>
  );
}
