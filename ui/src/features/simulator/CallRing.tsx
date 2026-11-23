import clsx from "clsx";
import { Phone, PhoneOff } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "../../components/Button";
import { t } from "../../i18n/t";
import type { SessionState } from "./useCallSession";

const RING_TONES: Record<SessionState, string> = {
  idle: "border-border",
  connecting: "border-info",
  listening: "border-accent",
  thinking: "border-warning",
  speaking: "border-success",
  ended: "border-border",
  error: "border-danger",
};

export function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(
    () => window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const listener = () => setReduced(media.matches);
    media.addEventListener("change", listener);
    return () => media.removeEventListener("change", listener);
  }, []);
  return reduced;
}

export function CallRing({
  state,
  active,
  levelDb,
  onStart,
  onHangup,
}: {
  state: SessionState;
  active: boolean;
  levelDb: number;
  onStart: () => void;
  onHangup: () => void;
}) {
  const reduced = useReducedMotion();
  const levelScale = 1 + (Math.max(-60, Math.min(0, levelDb)) + 60) / 60 * 0.08;
  return (
    <div
      className="relative flex h-40 w-40 items-center justify-center"
      data-state={state}
      data-reduced-motion={reduced ? "true" : "false"}
    >
      <span
        aria-hidden="true"
        className={clsx(
          "absolute inset-2 rounded-full border-2 transition-colors",
          RING_TONES[state],
          active && !reduced && "motion-safe:animate-pulse",
        )}
        style={{ transform: active ? `scale(${levelScale})` : undefined }}
      />
      <span
        aria-hidden="true"
        className={clsx(
          "absolute inset-6 rounded-full border",
          active ? "border-accent/30" : "border-border/60",
        )}
      />
      <Button
        size="lg"
        variant={active ? "danger" : "primary"}
        iconOnly
        className="h-11 w-11 rounded-pill"
        aria-label={active ? t("sim.hangup") : t("sim.call")}
        tooltip={active ? t("sim.hangup") : t("sim.call")}
        icon={active ? <PhoneOff className="h-5 w-5" /> : <Phone className="h-5 w-5" />}
        onClick={active ? onHangup : onStart}
      />
    </div>
  );
}
