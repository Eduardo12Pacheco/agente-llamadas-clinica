import { Send } from "lucide-react";
import { useState, type KeyboardEvent } from "react";
import { t } from "../i18n/t";
import { Button } from "./Button";

export function Composer({
  onSend,
  disabled,
  placeholder,
}: {
  onSend: (text: string) => void;
  disabled?: boolean;
  placeholder?: string;
}) {
  const [value, setValue] = useState("");

  const send = () => {
    const text = value.trim();
    if (!text) return;
    onSend(text);
    setValue("");
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      send();
    }
  };

  return (
    <div role="group" className="flex items-end gap-2 border-t border-border p-3">
      <textarea
        value={value}
        onChange={(event) => setValue(event.target.value)}
        onKeyDown={handleKeyDown}
        rows={1}
        disabled={disabled}
        placeholder={placeholder ?? t("composer.placeholder")}
        aria-label={placeholder ?? t("composer.placeholder")}
        className="max-h-36 min-h-9 flex-1 resize-none rounded-sm border border-border bg-surface px-3 py-2 type-body focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]"
      />
      <Button
        variant="primary"
        iconOnly
        disabled={disabled || !value.trim()}
        aria-label={t("composer.sendAria")}
        tooltip={t("composer.sendAria")}
        icon={<Send className="h-4 w-4" />}
        onClick={send}
      />
    </div>
  );
}
