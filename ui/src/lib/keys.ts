import { useCallback, useEffect } from "react";

interface ListNavigationOptions {
  ids: string[];
  selected: string | null;
  onSelect: (id: string) => void;
  enabled?: boolean;
}

/** `j`/`k` move through a list, Enter opens, Esc clears (DESIGN §6.9). */
export function useListNavigation({
  ids,
  selected,
  onSelect,
  enabled = true,
}: ListNavigationOptions): void {
  const handler = useCallback(
    (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      const index = selected ? ids.indexOf(selected) : -1;
      if (event.key === "j" || event.key === "ArrowDown") {
        event.preventDefault();
        const next = ids[Math.min(ids.length - 1, index + 1)];
        if (next) onSelect(next);
      } else if (event.key === "k" || event.key === "ArrowUp") {
        event.preventDefault();
        const previous = ids[Math.max(0, index - 1)];
        if (previous) onSelect(previous);
      } else if (event.key === "Enter" && selected) {
        event.preventDefault();
        onSelect(selected);
      } else if (event.key === "Escape" && selected) {
        event.preventDefault();
      }
    },
    [ids, selected, onSelect],
  );

  useEffect(() => {
    if (!enabled) return;
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [enabled, handler]);
}

/** Global ⌘K / Ctrl+K listener. */
export function useCommandShortcut(onOpen: () => void): void {
  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        onOpen();
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [onOpen]);
}
