import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
import { describe, expect, it } from "vitest";

const root = resolve(process.cwd(), "src");
const textLiteral = /(?<![=<>-])>\s*([A-Za-zÁÉÍÓÚáéíóúÑ][^<>{}\n]{1,})</g;
const attributeLiteral =
  /\b(?:aria-label|title|placeholder|alt)="([^"]*[A-Za-zÁÉÍÓÚáéíóúñÑ]{2,}[^"]*)"/g;

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return files(path);
    if (!path.endsWith(".tsx") || path.endsWith(".test.tsx")) return [];
    return [path];
  });
}

describe("i18n literal scan", () => {
  it("keeps JSX text and accessible attributes out of components", () => {
    const offences: string[] = [];
    for (const file of files(root)) {
      if (file.includes(`${join("src", "i18n")}`)) continue;
      const source = readFileSync(file, "utf8");
      for (const pattern of [textLiteral, attributeLiteral]) {
        pattern.lastIndex = 0;
        for (const match of source.matchAll(pattern)) {
          const line = source.slice(0, match.index).split("\n").length;
          offences.push(`${file.replace(`${process.cwd()}/`, "")}:${line}: ${match[0].trim()}`);
        }
      }
    }
    expect(offences).toEqual([]);
  });
});
