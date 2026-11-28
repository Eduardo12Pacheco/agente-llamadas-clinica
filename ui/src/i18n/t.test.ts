import { describe, expect, it } from "vitest";
import { t } from "./t";

describe("t", () => {
  it("resolves nested keys and interpolates variables", () => {
    expect(t("calls.title")).toBe("Llamadas");
    expect(t("calls.latencyStt", { ms: "412 ms" })).toBe("STT 412 ms");
    expect(t("topbar.modelOk", { model: "qwen2.5:7b-instruct" })).toBe(
      "Ollama · qwen2.5:7b-instruct",
    );
  });

  it("keeps an unknown placeholder rather than printing undefined", () => {
    expect(t("topbar.modelOk", {})).toBe("Ollama · {model}");
  });
});
