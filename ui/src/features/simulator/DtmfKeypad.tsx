import { ChevronDown, ChevronUp } from "lucide-react";
import { useState } from "react";
import { Button } from "../../components/Button";
import { t, type MessageKey } from "../../i18n/t";

const KEYS: Array<{ digit: string; label: MessageKey }> = [
  { digit: "1", label: "sim.key1" },
  { digit: "2", label: "sim.key2" },
  { digit: "3", label: "sim.key3" },
  { digit: "4", label: "sim.key4" },
  { digit: "5", label: "sim.key5" },
  { digit: "6", label: "sim.key6" },
  { digit: "7", label: "sim.key7" },
  { digit: "8", label: "sim.key8" },
  { digit: "9", label: "sim.key9" },
  { digit: "*", label: "sim.keyStar" },
  { digit: "0", label: "sim.key0" },
  { digit: "#", label: "sim.keyHash" },
];

export function DtmfKeypad({
  disabled,
  onDigit,
}: {
  disabled?: boolean;
  onDigit: (digit: string) => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex flex-col gap-2">
      <Button
        size="sm"
        variant="ghost"
        className="self-start"
        icon={open ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
      >
        {open ? t("sim.keypadHide") : t("sim.keypadShow")}
      </Button>
      {open ? (
        <div
          className="grid w-44 grid-cols-3 gap-1"
          role="group"
          aria-label={t("sim.keypad")}
        >
          {KEYS.map(({ digit, label }) => (
            <Button
              key={digit}
              variant="ghost"
              size="sm"
              className="h-8"
              disabled={disabled}
              aria-label={t(label)}
              onClick={() => onDigit(digit)}
            >
              {digit}
            </Button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
