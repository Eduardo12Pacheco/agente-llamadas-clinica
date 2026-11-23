import clsx from "clsx";
import type { ReactNode } from "react";

export type BubbleRole = "caller" | "agent" | "human" | "system";

export function ChatBubble({
  role,
  text,
  caption,
  timestamp,
  latency,
  interrupted,
  details,
}: {
  role: BubbleRole;
  text: string;
  caption?: string;
  timestamp?: string;
  latency?: ReactNode;
  interrupted?: boolean;
  details?: ReactNode;
}) {
  if (role === "system") {
    return (
      <div className="my-1 flex justify-center">
        <details className="max-w-[85%] text-center">
          <summary className="cursor-pointer list-none type-caption text-subtle">
            {text}
            {interrupted ? ` · ${caption ?? ""}` : ""}
          </summary>
          {details ? <div className="mt-1 rounded-sm border border-border bg-surface px-3 py-2 text-left">{details}</div> : null}
        </details>
      </div>
    );
  }
  const outgoing = role !== "caller";
  return (
    <div className={clsx("flex w-full", outgoing ? "justify-end" : "justify-start")}>
      <div className={clsx("max-w-[72%]", outgoing ? "items-end" : "items-start")}>
        {caption ? <p className="mb-1 type-caption text-subtle">{caption}</p> : null}
        <div
          className={clsx(
            "rounded-md px-3 py-2 type-body whitespace-pre-wrap break-words",
            role === "caller" && "bg-surface-2 text-text",
            role === "agent" && "bg-accent-soft text-text",
            role === "human" && "bg-info-soft text-text",
          )}
        >
          {text}
        </div>
        {interrupted ? <p className="mt-1 type-caption text-subtle">{caption ?? ""}</p> : null}
        {latency ? <div className="mt-1 flex flex-wrap gap-1 text-subtle">{latency}</div> : null}
        {timestamp ? <p className="mt-1 type-caption tabular text-subtle">{timestamp}</p> : null}
      </div>
    </div>
  );
}
