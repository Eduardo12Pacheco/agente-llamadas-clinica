#!/usr/bin/env node
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const root = new URL("../src", import.meta.url).pathname;
const forbidden = /#[0-9a-fA-F]{3,8}\b|\brgb\(|\bhsl\(/;
const allowed = new Set(["styles/tokens.css"]);
const files = [];
function walk(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path);
    else if (/\.(ts|tsx|css)$/.test(name)) files.push(path);
  }
}
walk(root);
const offences = [];
for (const file of files) {
  const rel = relative(root, file).replaceAll("\\", "/");
  if (allowed.has(rel)) continue;
  const lines = readFileSync(file, "utf8").split("\n");
  lines.forEach((line, index) => {
    if (forbidden.test(line)) offences.push(`${rel}:${index + 1}: ${line.trim()}`);
  });
}
if (offences.length) {
  console.error("Raw color literals are forbidden outside styles/tokens.css:");
  for (const offence of offences) console.error(`  ${offence}`);
  process.exit(1);
}
console.log(`no raw colors in ${files.length} UI source files`);
