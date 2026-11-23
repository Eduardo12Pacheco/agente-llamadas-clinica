import { es, type Dictionary } from "./es-EC";

type Join<K extends string, P extends string> = P extends "" ? K : `${P}.${K}`;

export type DotPath<T, P extends string = ""> = {
  [K in keyof T & string]: T[K] extends string ? Join<K, P> : DotPath<T[K], Join<K, P>>;
}[keyof T & string];

export type MessageKey = DotPath<Dictionary>;

function lookup(path: string): string {
  let current: unknown = es;
  for (const part of path.split(".")) {
    if (typeof current !== "object" || current === null) return path;
    current = (current as Record<string, unknown>)[part];
  }
  return typeof current === "string" ? current : path;
}

export function t(key: MessageKey, vars?: Record<string, string | number>): string {
  const template = lookup(key);
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (match, name: string) =>
    name in vars ? String(vars[name]) : match,
  );
}
