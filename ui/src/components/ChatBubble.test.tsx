import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ChatBubble } from "./ChatBubble";

describe("ChatBubble", () => {
  it("positions caller and agent bubbles on opposite sides", () => {
    render(
      <>
        <ChatBubble role="caller" text="Hola" />
        <ChatBubble role="agent" text="Buenos días" caption="Agente" latency={<span>STT 412 ms</span>} />
      </>,
    );
    expect(screen.getByText("Hola").closest(".justify-start")).not.toBeNull();
    expect(screen.getByText("Buenos días").closest(".justify-end")).not.toBeNull();
    expect(screen.getByText("Agente")).toBeInTheDocument();
    expect(screen.getByText("STT 412 ms")).toBeInTheDocument();
  });

  it("expands system event details", () => {
    render(
      <ChatBubble role="system" text="Herramienta ejecutada" details={<p>Argumentos redactados</p>} />,
    );
    expect(screen.getByText("Herramienta ejecutada")).toBeInTheDocument();
    expect(screen.getByText("Argumentos redactados")).toBeInTheDocument();
  });
});
