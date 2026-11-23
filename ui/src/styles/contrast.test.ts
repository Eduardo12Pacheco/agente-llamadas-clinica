import { readFileSync } from "node:fs";
import { resolve as resolvePath } from "node:path";
import { describe, expect, it } from "vitest";

type Rgb = [number, number, number];

function parseBlock(source: string, selector: string): Record<string, string> {
  const start = source.indexOf(selector);
  if (start < 0) throw new Error(`missing block ${selector}`);
  const open = source.indexOf("{", start);
  const close = source.indexOf("}", open);
  const body = source.slice(open + 1, close);
  const vars: Record<string, string> = {};
  for (const match of body.matchAll(/--([a-z0-9-]+)\s*:\s*([^;]+);/g)) {
    vars[match[1] as string] = (match[2] as string).trim();
  }
  return vars;
}

function hexToRgb(value: string): Rgb {
  const hex = value.replace("#", "");
  const normalized =
    hex.length === 3
      ? hex
          .split("")
          .map((char) => char + char)
          .join("")
      : hex;
  return [
    Number.parseInt(normalized.slice(0, 2), 16),
    Number.parseInt(normalized.slice(2, 4), 16),
    Number.parseInt(normalized.slice(4, 6), 16),
  ];
}

function resolve(value: string, vars: Record<string, string>): Rgb {
  const trimmed = value.trim();
  if (trimmed.startsWith("#")) return hexToRgb(trimmed);
  const variable = /^var\(--([a-z0-9-]+)\)$/.exec(trimmed);
  if (variable) {
    const name = variable[1] as string;
    const next = vars[name];
    if (!next) throw new Error(`unresolved token --${name}`);
    return resolve(next, vars);
  }
  const mix = /^color-mix\(in srgb,\s*(.+?)\s+(\d+)%,\s*(.+)\)$/.exec(trimmed);
  if (mix) {
    const first = resolve(mix[1] as string, vars);
    const weight = Number(mix[2]) / 100;
    const second = resolve(mix[3] as string, vars);
    return [0, 1, 2].map((index) =>
      Math.round((first[index] as number) * weight + (second[index] as number) * (1 - weight)),
    ) as Rgb;
  }
  throw new Error(`unsupported color value: ${trimmed}`);
}

function channel(value: number): number {
  const srgb = value / 255;
  return srgb <= 0.03928 ? srgb / 12.92 : ((srgb + 0.055) / 1.055) ** 2.4;
}

function luminance(color: Rgb): number {
  return 0.2126 * channel(color[0]) + 0.7152 * channel(color[1]) + 0.0722 * channel(color[2]);
}

function ratio(foreground: Rgb, background: Rgb): number {
  const lighter = Math.max(luminance(foreground), luminance(background));
  const darker = Math.min(luminance(foreground), luminance(background));
  return (lighter + 0.05) / (darker + 0.05);
}

const source = readFileSync(resolvePath(process.cwd(), "src/styles/tokens.css"), "utf8");
const light = parseBlock(source, ":root");
const themes = {
  light,
  dark: { ...light, ...parseBlock(source, '[data-theme="dark"]') },
};

const pairs: Array<[string, string]> = [
  ["text", "bg"],
  ["text", "surface"],
  ["text", "surface-2"],
  ["text-muted", "bg"],
  ["text-muted", "surface"],
  ["text-muted", "surface-2"],
  ["text-subtle", "bg"],
  ["text-subtle", "surface"],
  ["text-subtle", "surface-2"],
  ["accent", "surface"],
  ["accent-fg", "accent"],
  ["accent", "accent-soft"],
  ["success-fg", "success-soft"],
  ["warning-fg", "warning-soft"],
  ["danger-fg", "danger-soft"],
  ["info-fg", "info-soft"],
];

describe.each(Object.entries(themes))("%s theme contrast", (_name, vars) => {
  it.each(pairs)("%s on %s meets WCAG AA", (foreground, background) => {
    const value = ratio(
      resolve(`var(--${foreground})`, vars),
      resolve(`var(--${background})`, vars),
    );
    expect(value).toBeGreaterThanOrEqual(4.5);
  });
});
