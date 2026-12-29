import { ESLint } from "eslint";
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.dirname(here);
const baselinePath = path.join(here, "eslint-baseline.json");
const capture = process.argv.includes("--capture-baseline");
const eslint = new ESLint({
  cwd: root,
  overrideConfigFile: path.join(here, "eslint.config.mjs"),
  // A comment in a source file must not silently turn off the gate.
  allowInlineConfig: false,
});
const results = await eslint.lintFiles(["adeline-core/src/**/*.{ts,tsx}", "adeline-ui/src/**/*.{ts,tsx}"]);
if (!results.length) throw new Error("No frontend files linted");
const counts = Object.create(null);
const details = new Map();
let problems = 0;
for (const file of results) {
  const rel = path.relative(root, file.filePath).split(path.sep).join("/");
  for (const message of file.messages) {
    // Parsing and configuration errors must always be fixed, never baselined.
    if (message.fatal || !message.ruleId) {
      console.error(rel + ":" + message.line + ": " + message.message);
      process.exitCode = 1;
      continue;
    }
    const key = JSON.stringify([rel, message.ruleId, message.messageId ?? "", message.severity]);
    counts[key] = (counts[key] ?? 0) + 1;
    if (!details.has(key)) details.set(key, []);
    details.get(key).push(message);
    problems++;
  }
}
if (process.exitCode) process.exit(process.exitCode);
const ordered = Object.fromEntries(Object.entries(counts).sort(([a],[b]) => a.localeCompare(b)));
if (capture) {
  writeFileSync(baselinePath, JSON.stringify({ version: 1, counts: ordered }, null, 2) + "\n");
  console.log("Captured baseline: " + problems + " findings across " + results.length + " files");
} else {
  const baseline = JSON.parse(readFileSync(baselinePath, "utf8"));
  if (baseline.version !== 1 || !baseline.counts) throw new Error("Invalid lint baseline");
  let regressions = 0;
  for (const [key, current] of Object.entries(counts)) {
    const allowed = baseline.counts[key] ?? 0;
    if (current > allowed) {
      regressions += current - allowed;
      const [file, rule] = JSON.parse(key);
      console.error(file + " — " + rule + " (" + current + " vs baseline " + allowed + ")");
      for (const m of details.get(key)) console.error("  " + m.line + ":" + m.column + " " + m.message);
    }
  }
  const remaining = Object.values(counts).reduce((a,b) => a+b, 0);
  const initial = Object.values(baseline.counts).reduce((a,b) => a+b, 0);
  console.log("ESLint: " + results.length + " files; " + remaining + " findings; baseline " + initial + "; " + regressions + " new findings.");
  if (regressions) process.exitCode = 1;
}
