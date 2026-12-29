/**
 * Narrow, dependency-locked frontend correctness checks using the existing
 * TypeScript parser. This supplements tsc; it is not a full ESLint ruleset.
 */
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import ts from "typescript";

export function lintSource(file, text) {
  const source = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true);
  const issues = [];
  const seenRanges = new Set();
  const add = (pos, message) => {
    const { line, character } = source.getLineAndCharacterOfPosition(pos);
    issues.push({ file, line: line + 1, column: character + 1, message });
  };
  function inspectComments(ranges) {
    for (const range of ranges ?? []) {
      if (seenRanges.has(range.pos)) continue;
      seenRanges.add(range.pos);
      const comment = text.slice(range.pos, range.end);
      // @ts-expect-error is allowed: TypeScript itself fails if the expected
      // diagnostic disappears. Global or unconditional suppression is not.
      if (/(?:^|\n)\s*(?:\/\/|\/\*|\*)\s*@ts-(?:ignore|nocheck)\b/.test(comment)) {
        add(range.pos, "Do not suppress TypeScript errors with @ts-ignore or @ts-nocheck.");
      }
    }
  }
  function walk(node) {
    inspectComments(ts.getLeadingCommentRanges(text, node.getFullStart()));
    inspectComments(ts.getTrailingCommentRanges(text, node.end));
    if (node.kind === ts.SyntaxKind.DebuggerStatement) {
      add(node.getStart(source), "Remove debugger statements before merging.");
    }
    ts.forEachChild(node, walk);
  }
  walk(source);
  return issues.sort((a,b) => a.line - b.line || a.column - b.column);
}

function filesIn(root) {
  const results = [];
  for (const entry of fs.readdirSync(root, { withFileTypes: true })) {
    const full = path.join(root, entry.name);
    if (entry.isDirectory() && !["node_modules", "dist", ".next"].includes(entry.name)) {
      results.push(...filesIn(full));
    } else if (entry.isFile() && /\.(?:ts|tsx|mts|cts)$/.test(entry.name) && !entry.name.endsWith(".d.ts")) {
      results.push(full);
    }
  }
  return results;
}

if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) {
  const roots = process.argv.slice(2);
  if (!roots.length) {
    console.error("Specify at least one source directory");
    process.exitCode = 1;
  } else {
    const files = roots.flatMap(filesIn);
    if (!files.length) {
      console.error("No TypeScript source files found");
      process.exitCode = 1;
    } else {
      const issues = files.flatMap(file => lintSource(file, fs.readFileSync(file, "utf8")));
      for (const item of issues) {
        console.error(`${item.file}:${item.line}:${item.column} ${item.message}`);
      }
      console.log(`Frontend correctness lint: ${files.length} TypeScript files, ${issues.length} issues`);
      if (issues.length) process.exitCode = 1;
    }
  }
}
