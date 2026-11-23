import * as RadixDialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "./Button";

export function Drawer({
  open,
  onOpenChange,
  title,
  description,
  children,
  footer,
  closeLabel,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children: ReactNode;
  footer?: ReactNode;
  closeLabel: string;
}) {
  return (
    <RadixDialog.Root open={open} onOpenChange={onOpenChange}>
      <RadixDialog.Portal>
        <RadixDialog.Overlay className="fixed inset-0 z-40 bg-black/30 data-[state=open]:animate-in" />
        <RadixDialog.Content
          className="fixed inset-y-0 right-0 z-50 flex w-full max-w-[480px] flex-col border-l border-border bg-surface shadow-pop"
          aria-describedby={description ? "drawer-description" : undefined}
          onEscapeKeyDown={() => onOpenChange(false)}
          onKeyDown={(event) => {
            if (event.key === "Escape") {
              event.preventDefault();
              onOpenChange(false);
            }
          }}
        >
          <header className="flex items-center justify-between gap-3 border-b border-border px-4 py-3">
            <RadixDialog.Title className="type-h3">{title}</RadixDialog.Title>
            <RadixDialog.Close asChild>
              <Button iconOnly variant="ghost" aria-label={closeLabel} tooltip={closeLabel} icon={<X className="h-4 w-4" />} />
            </RadixDialog.Close>
          </header>
          {description ? (
            <p id="drawer-description" className="px-4 pt-3 type-small text-muted">
              {description}
            </p>
          ) : null}
          <div className="scroll-pane flex-1 px-4 py-4">{children}</div>
          {footer ? <footer className="border-t border-border px-4 py-3">{footer}</footer> : null}
        </RadixDialog.Content>
      </RadixDialog.Portal>
    </RadixDialog.Root>
  );
}
