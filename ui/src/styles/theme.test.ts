import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

// Vitest runs from the ui/ package root.
const srcDir = join(process.cwd(), "src");
const stylesDir = join(srcDir, "styles");

// Tailwind's built-in radius keys; anything else must be declared in the @theme block.
const BUILT_IN = new Set(["none", "full", "xs", "2xl", "3xl", "4xl"]);

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return sourceFiles(path);
    return /\.tsx?$/.test(name) && !/\.test\.tsx?$/.test(name) ? [path] : [];
  });
}

describe("tailwind theme", () => {
  it("declares every custom rounded-* utility used by the components", () => {
    const css = readFileSync(join(stylesDir, "index.css"), "utf8");
    const theme = css.match(/@theme[^{]*\{([\s\S]*?)\n\}/)?.[1] ?? "";
    const declared = new Set([...theme.matchAll(/--radius-([\w-]+):/g)].map((m) => m[1]));

    const used = new Set<string>();
    for (const file of sourceFiles(srcDir)) {
      for (const m of readFileSync(file, "utf8").matchAll(/\brounded-([a-z0-9]+)\b/g)) {
        if (m[1]) used.add(m[1]);
      }
    }
    // Side variants (rounded-t-md, rounded-l-sm…) end in a size key the regex already captures.
    const sides = new Set(["t", "b", "l", "r", "s", "e", "tl", "tr", "bl", "br", "ss", "se", "es", "ee"]);
    const missing = [...used].filter((k) => !sides.has(k) && !BUILT_IN.has(k) && !declared.has(k));

    expect(missing).toEqual([]);
  });
});
