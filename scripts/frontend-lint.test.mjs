import { test } from "node:test";
import assert from "node:assert/strict";
import { lintSource } from "./frontend-lint.mjs";

test("flags silent typescript suppressions and debugger", () => {
  const source = "// @ts-nocheck\nconst a = 1;\n// @ts-ignore\na.missing;\ndebugger;";
  const issues = lintSource("example.ts", source);
  assert.deepEqual(issues.map(x => x.line), [1, 3, 5]);
});
test("does not mistake JSX, string literals or expect errors for violations", () => {
  const source = 'const label = "// @ts-ignore debugger;";\n// @ts-expect-error negative test\nconst a: number = "invalid";\nconst b = <span>debugger;</span>;';
  assert.deepEqual(lintSource("example.tsx", source), []);
});
test("flags block comment suppression", () => {
  assert.equal(lintSource("example.ts", "/* @ts-ignore */\nconst a=1;").length, 1);
});
